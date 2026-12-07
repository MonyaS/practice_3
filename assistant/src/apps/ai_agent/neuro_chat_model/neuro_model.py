import json
import time
from typing import Any, List, Optional, Sequence, Union, Callable, Literal
from typing import Dict

import backoff
import httpx
from httpx import Timeout
from itstep_logger import get_logger
from langchain_core.language_models import BaseChatModel
from langchain_core.language_models import LanguageModelInput
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs.chat_generation import (
    ChatGeneration,
)
from langchain_core.outputs.chat_result import ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langchain_openai.chat_models.base import WellKnownTools
from pydantic import Field

from apps.ai_agent.tools.utils import convert_to_neuro_tool
from config import projectId, NEURO_HOST, NEURO_TOKEN
from apps.ai_agent.attachments import attachments_to_files_data

log = get_logger()


def log_backoff(details):
    log.warning(
        "Retrying %(target)s in %(wait).1f seconds (try %(tries)d) due to exception: %(exception)s",
        details,
    )


def _first_int(source: dict, *keys: str) -> int:
    # neuro may echo openai/gemini/langchain token key names — take the first present
    for key in keys:
        value = source.get(key)
        if isinstance(value, (int, float)):
            return int(value)
    return 0


def _find_call_list(tools) -> list:
    # neuro's function-call payload nests the calls under data["tools"]; the exact
    # key varies, so return the first value that is a list of {"name": ...} dicts.
    if not isinstance(tools, dict):
        return []
    for value in tools.values():
        if isinstance(value, list) and any(isinstance(i, dict) and "name" in i for i in value):
            return value
    return []


def _to_usage_metadata(tokens) -> dict:
    """Normalize neuro token counts into LangChain UsageMetadata so callback
    handlers (e.g. DebugHandler) read real input/output/cache token counts."""
    if not isinstance(tokens, dict):
        return {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
                "input_token_details": {"cache_read": 0}}
    input_tokens = _first_int(tokens, "input_tokens", "prompt_tokens",
                              "prompt_token_count", "promptTokenCount")
    output_tokens = _first_int(tokens, "output_tokens", "completion_tokens",
                               "candidates_token_count", "candidatesTokenCount")
    cached = _first_int(tokens, "cached_tokens", "cache_read",
                        "cached_content_token_count", "cachedContentTokenCount")
    total = _first_int(tokens, "total_tokens", "total_token_count", "totalTokenCount") \
        or (input_tokens + output_tokens)
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total,
        "input_token_details": {"cache_read": cached},
    }


class NeuroChatModel(BaseChatModel):
    """Wraps Neuro chat endpoint under LangChain."""

    @property
    def _llm_type(self) -> str:
        return "neuro-chat"

    neuro_url: str = NEURO_HOST.get()
    neuro_token: str = NEURO_TOKEN.get()

    provider: str = Field(alias="provider")
    model_name: str = Field(alias="model")
    temperature: float = Field(default=0.7)
    max_tokens: int = Field(default=512)
    top_p: float = Field(default=1)
    timeout: Optional[int] = None
    stop: Optional[List[str]] = None
    max_retries: int = Field(default=3)

    def _generate(self, messages: List[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        config = {
            "temperature": self.temperature,
            "top_p": self.top_p,
            "frequency_penalty": 0,
            "presence_penalty": 0,
        }
        function_declarations = []
        if kwargs.get("tools", None):
            function_declarations = kwargs["tools"]
        if "gpt-5" in self.model_name:
            config["max_completion_tokens"] = self.max_tokens
        else:
            config["max_tokens"] = self.max_tokens
        if stop or self.stop:
            config["stop"] = stop or self.stop
        # Create history of messages
        prompt = []
        function_response = []
        previous_context = []
        files_data = []
        for message in messages:
            if message.type == "system":
                if isinstance(message.content, list):
                    for system_prompt in message.content:
                        prompt.append({"role": "system", "content": system_prompt['text']})
                else:
                    prompt.append({"role": "system", "content": message.content})
            elif message.type == "human":
                prompt.append({"role": "user", "content": message.content})
                # Вкладення (кадри) їдуть у neuro ПОСИЛАННЯМИ — качає й інлайнить їх
                # neuro. Беремо з останнього human-повідомлення: neuro так само
                # чіпляє картинки до останнього user-ходу.
                if attachments := message.additional_kwargs.get("attachments"):
                    files_data = attachments_to_files_data(attachments)
            elif message.type == "ai":
                if message.tool_calls:
                    # last_human_message = next((m for m in reversed(prompt) if m["role"] == "user"), None)
                    for tool_data in message.tool_calls:
                        previous_context.append(
                            {
                                "user": "",
                                "model": json.dumps(
                                    {
                                        "name": tool_data["name"],
                                        "args": tool_data.get("args", {}),
                                        "id": tool_data["id"]
                                    }
                                )
                            }
                        )
                else:
                    prompt.append({"role": "assistant", "content": message.content})
            # elif message.type == "function":
            #     prompt.append({"role": "function", "content": message.content})
            elif message.type == "tool":
                tool_name = message.additional_kwargs.get("name", message.name or "")
                function_response.append({
                    "name": tool_name,
                    "id": message.tool_call_id,
                    "response": {
                        "result": message.content
                    },
                    "meta_data": {
                        "name": tool_name,
                        "id": message.tool_call_id,
                        "args": []
                    }
                })
            else:
                raise ValueError(f"Unknown message type: {message.type}")

        payload = {
            "service": self.provider,
            "project_id": projectId.get(),
            "model": self.model_name,
            "config": config,
            "use_cache": kwargs.get("use_cache", False),
            "prompt": prompt,
            "function_declarations": function_declarations
        }
        # Add function response to payload if exists (for tool calls)
        if function_response:
            payload["function_response"] = function_response
        if previous_context:
            payload["previous_context"] = previous_context
        if files_data:
            payload["files_data"] = files_data
        url = f"{self.neuro_url}/api/v1/run"
        headers = {
            "Authorization": f"Bearer {self.neuro_token}",
            "Content-Type": "application/json",
        }
        data = self.send_request(url=url, headers=headers, payload=payload)
        # TODO Need to add max tokens error process
        if data.get("status") != "success":
            log.error(f"Neuro error. Payload:{payload}")
            raise ValueError(f"Neuro API returned error status: {data}")

        content = data.get("response", "")

        # Get generated files from response
        if isinstance(content, dict) and "files" in content:
            #
            message = content.get("text", "") + "\n"
            for file in content["files"]:
                message += f"{file} \n"
            message = AIMessage(content=message)
            finish_reason = "stop"
        elif data.get("tools", None) and data.get("tools", {}).get("is_function_call", False):
            # calls live in the response list, or nested under data["tools"] when response is text
            raw_calls = content if isinstance(content, list) else _find_call_list(data.get("tools", {}))
            tool_calls = []
            for call in raw_calls:
                if not isinstance(call, dict) or "name" not in call:
                    continue
                tool_calls.append({
                    "name": call["name"],
                    "args": call.get("args") or {},
                    "id": call.get("id") or f"call_{call['name']}"
                })
            if tool_calls:
                log.debug(f"Execute function: {tool_calls}")
                message = AIMessage(
                    content=content if isinstance(content, str) else json.dumps(content),
                    tool_calls=tool_calls  # This must be a list
                )
                finish_reason = "tool_calls"
            else:
                log.warning(f"is_function_call set but no call dicts found. tools={data.get('tools')}")
                message = AIMessage(content=content if isinstance(content, str) else json.dumps(content))
                finish_reason = "stop"
        else:
            message = AIMessage(content=content)
            finish_reason = "stop"

        message.usage_metadata = _to_usage_metadata(data.get("tokens"))
        generation = ChatGeneration(
            message=message,
            generation_info={"finish_reason": finish_reason}
        )
        output = {
            "token_usage": data.get("tokens"),
            "model_name": self.model_name,
            "status": data["status"],
            "time": data["time"],
        }
        return ChatResult(generations=[generation], llm_output=output)

    @backoff.on_exception(
        backoff.expo,
        (httpx.RequestError, httpx.HTTPStatusError),
        max_tries=5,
        on_backoff=log_backoff,
    )
    def send_request(self, url, headers, payload, retry_delay=10):
        max_retries = self.max_retries
        with httpx.Client(timeout=Timeout(timeout=self.timeout or 1200)) as client:
            for attempt in range(max_retries + 1):  # +1 to include the initial attempt
                resp = client.post(url, headers=headers, json=payload)
                if resp.status_code == 404:
                    raise ValueError(f"404 Not Found: {url} (check endpoint)")

                if resp.status_code in [429, 500]:
                    if attempt < max_retries:
                        # Exponential backoff: wait longer after each retry
                        wait_time = retry_delay * (2 ** attempt)
                        time.sleep(wait_time)
                        continue  # Retry the request
                    else:
                        raise ValueError(
                            f"{resp.status_code} from neuro: max retries ({max_retries}) exceeded "
                            f"for {url}. Body: {resp.text}"
                        )
                data = resp.json()
                if data["status"] == "fail":
                    if data["reason"] and "This model is currently experiencing high demand" in data["reason"]:
                        log.warning(f"Model is experiencing high demand.")
                        if attempt < max_retries:
                            wait_time = retry_delay * (2 ** attempt)
                            time.sleep(wait_time)
                            continue
                    if data["reason"] is None and data["response"] == "":
                        log.warning("Neuro API returned fail status without reason, retrying...")
                        if attempt < max_retries:
                            wait_time = retry_delay * (2 ** attempt)
                            time.sleep(wait_time)
                            continue
                resp.raise_for_status()
                return resp.json()
        resp.raise_for_status()
        return resp.json()

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        raise NotImplementedError("Async generation is not implemented for this model.")

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        raise NotImplementedError("Streaming is not implemented for this model.")

    @property
    def _identifying_params(self) -> Dict[str, Any]:
        return {"model_name": self.model_name, "temperature": self.temperature}

    def bind_tools(
            self,
            tools: Sequence[Union[dict[str, Any], type, Callable, BaseTool]],
            *,
            tool_choice: Optional[
                Union[dict, str, Literal["auto", "none", "required", "any"], bool]
            ] = None,
            strict: Optional[bool] = None,
            parallel_tool_calls: Optional[bool] = None,
            **kwargs: Any,
    ) -> Runnable[LanguageModelInput, BaseMessage]:
        """Bind tool-like objects to this chat model.
    
        Assumes model is compatible with OpenAI tool-calling API.
    
        Args:
            tools: A list of tool definitions to bind to this chat model.
                Supports any tool definition handled by
                :meth:`langchain_core.utils.function_calling.convert_to_openai_tool`.
            tool_choice: Which tool to require the model to call. Options are:
    
                - str of the form ``'<<tool_name>>'``: calls <<tool_name>> tool.
                - ``'auto'``: automatically selects a tool (including no tool).
                - ``'none'``: does not call a tool.
                - ``'any'`` or ``'required'`` or ``True``: force at least one tool to be called.
                - dict of the form ``{"type": "function", "function": {"name": <<tool_name>>}}``: calls <<tool_name>> tool.
                - ``False`` or ``None``: no effect, default OpenAI behavior.
            strict: If True, model output is guaranteed to exactly match the JSON Schema
                provided in the tool definition. The input schema will also be validated according to the
                `supported schemas <https://platform.openai.com/docs/guides/structured-outputs/supported-schemas?api-mode=responses#supported-schemas>`__.
                If False, input schema will not be validated and model output will not
                be validated.
                If None, ``strict`` argument will not be passed to the model.
            parallel_tool_calls: Set to ``False`` to disable parallel tool use.
                Defaults to ``None`` (no specification, which allows parallel tool use).
            kwargs: Any additional parameters are passed directly to
                :meth:`~langchain_openai.chat_models.base.ChatOpenAI.bind`.
    
        .. versionchanged:: 0.1.21
    
            Support for ``strict`` argument added.
    
        """  # noqa: E501

        if parallel_tool_calls is not None:
            kwargs["parallel_tool_calls"] = parallel_tool_calls
        unneeded_tools = ["ls", "read_file", "write_file", "edit_file", "glob", "grep"]
        formatted_tools = [
            convert_to_neuro_tool(tool, strict=strict)
            for tool in tools
            if tool.name not in unneeded_tools
        ]

        tool_names = []
        for tool in formatted_tools:
            if "function" in tool:
                tool_names.append(tool["function"]["name"])
            elif "name" in tool:
                tool_names.append(tool["name"])
            else:
                pass
        if tool_choice:
            if isinstance(tool_choice, str):
                # tool_choice is a tool/function name
                if tool_choice in tool_names:
                    tool_choice = {
                        "type": "function",
                        "function": {"name": tool_choice},
                    }
                elif tool_choice in WellKnownTools:
                    tool_choice = {"type": tool_choice}
                # 'any' is not natively supported by OpenAI API.
                # We support 'any' since other models use this instead of 'required'.
                elif tool_choice == "any":
                    tool_choice = "required"
                else:
                    pass
            elif isinstance(tool_choice, bool):
                tool_choice = "required"
            elif isinstance(tool_choice, dict):
                pass
            else:
                raise ValueError(
                    f"Unrecognized tool_choice type. Expected str, bool or dict. "
                    f"Received: {tool_choice}"
                )
            kwargs["tool_choice"] = tool_choice
        return super().bind(tools=formatted_tools, **kwargs)
