import json
import re
import time
import traceback
import uuid
from datetime import datetime
from typing import Dict
from zoneinfo import ZoneInfo

import httpx
from google.genai import errors as genai_errors
from itstep_logger import get_logger
from langchain.agents.middleware import SummarizationMiddleware
from langchain.messages import AIMessage
from langchain_classic.agents import AgentExecutor
from langchain_classic.agents import create_tool_calling_agent
from langchain_core.chat_history import InMemoryChatMessageHistory
from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables.history import RunnableWithMessageHistory

from langchain_google_genai import ChatGoogleGenerativeAI

from apps.ai_agent.custom_deep_agent import custom_create_deep_agent
from apps.ai_agent.neuro_chat_model import NeuroChatModel
from apps.ai_agent.prompt_builder import build_assistant_prompt, split_last_user_message
from apps.ai_agent.attachments import (
    attachments_to_content_blocks,
    extract_text,
    frames_timeline,
)
from config import GEMINI_TOKEN, projectId
from apps.ai_agent.tools.debug_middleware import ToolCallRecorder, DebugHandler
from apps.ai_agent.tools.neuro_usage_logger import NeuroUsageLogger
from apps.ai_agent.tools.truncate_middleware import ToolCallTruncateMiddleware
from apps.ai_agent.tools.utils import get_tools_for_assistant
from apps.assistants.assistant_class import Assistant
from apps.assistants.enums import AssistantType
from apps.assistants.sql_service import get_assistants_from_filter
from apps.messages.message_class import Message
from apps.messages.sql_service import add_message
from apps.prompts.prompt_class import Prompt
from apps.prompts.sql_service import get_prompt_variables
from apps.runs.run_class import Run
from apps.runs.sql_service import add_run, update_run
from sql_services import AssistantModel

original_send = httpx.Client.send

# def patched_send(self, request, *args, **kwargs):
#     print("\n================ REQUEST ================")
#     print("METHOD:", request.method)
#     print("URL:", request.url)
#
#     try:
#         body = request.content.decode()
#         print("\nBODY:")
#         print(json.dumps(json.loads(body), ensure_ascii=False))
#     except Exception:
#         print(request.content)
#
#     response = original_send(self, request, *args, **kwargs)
#
#     print("\n================ RESPONSE ================")
#     print("STATUS:", response.status_code)
#
#     try:
#         print(json.dumps(response.json(), ensure_ascii=False))
#     except Exception:
#         print(response.text)
#
#     return response
#
#
# httpx.Client.send = patched_send

logger = get_logger()

# Ceiling on the model's output tokens when neither the run nor the assistant card asks
# for a specific one. Kept at the historical value so nothing changes for assistants that
# leave the field empty.
DEFAULT_MAX_COMPLETION_TOKENS = 8192


class CustomSummarizationMiddleware(SummarizationMiddleware):
    pass


class LLMAgent:
    well_known_tools = [
        "itstep_mcp",
        "itstep_mcp_lbapi",
        "itstep_mcp_sintegrum",
        "search_for_context"
    ]
    # Retry policy for temporary Gemini 5xx errors (503 UNAVAILABLE "high demand")
    llm_retry_attempts = 10
    llm_retry_delay_seconds = 20

    def __init__(self, run: Run):
        self.llm_agent = None
        self.assistant: Assistant = run.assistant
        self.thread = run.thread
        self.run = run

    def _invoke_with_retry(self, invoke_dict, config):
        for attempt in range(1, self.llm_retry_attempts + 1):
            try:
                return self.llm_agent.invoke(invoke_dict, config)
            except genai_errors.ServerError as ex:
                if attempt == self.llm_retry_attempts:
                    logger.error(
                        f"Gemini server error, all {self.llm_retry_attempts} attempts exhausted: {ex}")
                    raise
                logger.warning(
                    f"Gemini server error ({ex}), retry {attempt}/{self.llm_retry_attempts} "
                    f"in {self.llm_retry_delay_seconds}s")
                time.sleep(self.llm_retry_delay_seconds)

    def invoke(self):
        self.run.started_at = datetime.now().timestamp()
        update_run(
            self.thread.thread_id,
            self.run.run_id,
            update_data={
                "started_at": self.run.started_at,
            }
        )
        add_run(self.run)
        messages = []
        for msg in self.thread.messages:
            if msg.role == "user":
                messages.append(self._human_message(msg))
            elif msg.role == "assistant":
                # Restore tool-call AIMessages with their tool_calls list, not just plain text
                if msg.metadata and isinstance(msg.metadata, dict) and msg.metadata.get("type") == "tool_call":
                    data = json.loads(msg.content)
                    messages.append(AIMessage(
                        content=data.get("content", ""),
                        tool_calls=data.get("tool_calls", [])
                    ))
                else:
                    messages.append(AIMessage(content=msg.content))
            elif msg.role == "tool":
                tool_output = json.loads(msg.content)
                output = tool_output["output"]
                # output may be a parsed JSON object when the tool returned structured data
                if not isinstance(output, str):
                    output = json.dumps(output, ensure_ascii=False)
                messages.append(ToolMessage(content=output, tool_call_id=tool_output["tool_call_id"]))

        for msg in self.run.additional_messages:
            msg['thread_id'] = self.thread.thread_id
            msg_obj = Message.create_message(msg)
            # msg тут — dict (вище в нього пишуть ключ), тому читати треба з msg_obj:
            # msg.content / msg.role падали б AttributeError, якби цей блок колись
            # отримав непорожні additional_messages.
            if msg_obj.role == "user":
                messages.append(self._human_message(msg_obj))
            elif msg_obj.role == "assistant":
                messages.append(AIMessage(content=msg_obj.content))

        # Останнє повідомлення користувача — окремо від історії. Раніше воно йшло в модель
        # ДВІЧІ: цілком у chat_history і ще раз текстом через ("user", "{input}") —
        # на транскриптах по 20k токенів це подвоювало вартість запиту.
        history_messages, last_message = split_last_user_message(messages)
        # Рядком — для sequential-flow: FlowEngine приймає текст.
        user_input = extract_text(last_message.content) if last_message else ""

        if self.assistant.assistant_type == AssistantType.SEQUENTIAL_FLOW:
            return self._invoke_flow(user_input)

        try:
            # Recorder saves each tool call to DB the moment it completes (not buffered).
            # Must be in config callbacks, not model callbacks — tool events are agent-level.
            recorder = ToolCallRecorder(on_step=self._save_tool_step)

            if self.assistant.subagents:
                config = self.initialize_llm_agent_from_assistant(
                    model=self.assistant.model,
                    temperature=self.assistant.temperature,
                    language=self.run.language,
                    max_completion_tokens=self.run.max_completion_tokens,
                    additional_instructions=self.run.additional_instructions
                )
                config["callbacks"] = [recorder]
                invoke_dict = {"messages": messages}
                invoke_dict["current_date"] = datetime.now(ZoneInfo("Europe/Kyiv")).strftime("%d/%m/%Y")
                # Global defaults from DB; thread prompt_data below overrides them
                invoke_dict.update(get_prompt_variables())
                # Get prompt formating, if exist
                if self.thread.metadata:
                    prompt_formating = self.thread.metadata.get("prompt_data")
                    if prompt_formating and isinstance(prompt_formating, dict):
                        invoke_dict.update(prompt_formating)

                response_data: dict = self._invoke_with_retry(invoke_dict, config)

                for message in reversed(response_data["messages"]):
                    if isinstance(message, AIMessage):
                        response = message
                        break
                else:
                    raise ValueError(f"AI answer is empty or malformed. Received: {type(response_data)}")
            else:
                # Повідомлення цілком (не текст): у ньому кадри — блоки контенту для gemini
                # або посилання в additional_kwargs для neuro. Рендериться через
                # MessagesPlaceholder("input"), тому нічого не стрінгується.
                invoke_dict = {"input": [last_message] if last_message else []}

                invoke_dict["current_date"] = datetime.now(ZoneInfo("Europe/Kyiv")).strftime("%d/%m/%Y")
                # Global defaults from DB; thread prompt_data below overrides them
                invoke_dict.update(get_prompt_variables())
                # Get prompt formating, if exist
                if self.thread.metadata:
                    prompt_formating = self.thread.metadata.get("prompt_data")
                    if prompt_formating and isinstance(prompt_formating, dict):
                        invoke_dict.update(prompt_formating)

                config = self.initialize_llm_assistant_from_assistant(
                    assistant_id=self.assistant.assistant_id,
                    model=self.assistant.model,
                    temperature=self.assistant.temperature,
                    language=self.run.language,
                    max_completion_tokens=self.run.max_completion_tokens,
                    message_history=history_messages,
                    additional_instructions=self.run.additional_instructions
                )
                config["callbacks"] = [recorder]

                response_data: AIMessage = self._invoke_with_retry(invoke_dict, config)

                if isinstance(response_data, dict) and "output" in response_data:
                    response = AIMessage(content=response_data["output"])
                elif hasattr(response_data, "content"):
                    response = response_data
                else:
                    raise ValueError(f"AI answer is empty or malformed. Received: {type(response_data)}")

            self.tools = config.pop("used_tools")

            # Normal response
            ai_message = Message(
                message_id=f"msg_{uuid.uuid4()}",
                thread_id=self.thread.thread_id,
                assistant_id=self.assistant.assistant_id,
                run_id=self.run.run_id,
                role="assistant",
                content=response.text
            )
            add_message(ai_message)
        except Exception as ex:
            self.run.failed_at = datetime.now().timestamp()
            self.run.status = "fail"

            exception_text = str(ex)
            match = re.search(r"missing variables\s+\{([^}]+)\}", exception_text)

            if match:
                # Catch error, if some variables is missing
                variables = re.findall(r"'([^']+)'", match.group(1))
                self.run.last_error = f"Missed needed variables: {variables}. Pass it throw thread metadata with \"prompt_data\"."
            else:
                tb = traceback.format_exc()
                logger.error(f"Error: {exception_text}\n{tb}",)
                self.run.last_error = exception_text

            update_run(
                self.thread.thread_id,
                self.run.run_id,
                update_data={
                    "failed_at": self.run.failed_at,
                    "status": self.run.status,
                    "last_error": self.run.last_error
                }
            )
            return self.run.__dict__, 500

        self.run.completed_at = datetime.now().timestamp()
        self.run.status = "completed"
        update_run(
            self.thread.thread_id,
            self.run.run_id,
            update_data={
                "completed_at": self.run.completed_at,
                "status": self.run.status,
            }
        )

        return self.run.__dict__, 200

    def _human_message(self, msg) -> HumanMessage:
        """Повідомлення користувача з вкладеннями.

        Два маршрути:
        * gemini — провайдера кличемо самі, тому вміст кадрів інлайниться тут;
        * решта — кадри їдуть ПОСИЛАННЯМИ у neuro через additional_kwargs, а він
          качає й інлайнить їх сам (наш файловий недосяжний для провайдерів).

        Без вкладень поведінка не змінюється: content лишається текстом.
        """
        attachments = getattr(msg, "attachments", None)

        if not attachments:
            return HumanMessage(content=msg.content)

        if self.assistant.provider == "gemini":
            return HumanMessage(content=attachments_to_content_blocks(msg.content, attachments))

        return HumanMessage(
            content=msg.content + frames_timeline(attachments),
            additional_kwargs={"attachments": attachments},
        )

    def _invoke_flow(self, user_input: str):
        # Sequential-flow assistant: run the stage-flow graph instead of the plain agent.
        # The user message is already persisted in the thread; save the stage answer and finish the run.
        from apps.flows.flow_engine import FlowEngine  # noqa: PLC0415
        try:
            result = FlowEngine(self.assistant).run(self.thread.thread_id, user_input)
            add_message(self._make_message(
                "assistant",
                result["response"],
                metadata={
                    "stage_id": result["stage"]["id"],
                    "transitioned_from": result["transitioned_from"],
                },
            ))
        except Exception as ex:
            self.run.failed_at = datetime.now().timestamp()
            self.run.status = "fail"
            self.run.last_error = str(ex)
            logger.error(f"Flow run error: {ex}\n{traceback.format_exc()}")
            update_run(self.thread.thread_id, self.run.run_id, update_data={
                "failed_at": self.run.failed_at,
                "status": self.run.status,
                "last_error": self.run.last_error,
            })
            return self.run.__dict__, 500

        self.run.completed_at = datetime.now().timestamp()
        self.run.status = "completed"
        update_run(self.thread.thread_id, self.run.run_id, update_data={
            "completed_at": self.run.completed_at,
            "status": self.run.status,
        })
        return self.run.__dict__, 200

    def _make_message(self, role: str, content: str, metadata=None, created_at=None) -> Message:
        # Shortcut to build a Message with the current thread/run context
        return Message(
            message_id=f"msg_{uuid.uuid4()}",
            thread_id=self.thread.thread_id,
            assistant_id=self.assistant.assistant_id,
            run_id=self.run.run_id,
            role=role,
            content=content,
            metadata=metadata,
            created_at=created_at,
        )

    def _save_tool_step(self, action, start_ts: float, observation: str, end_ts: float, seen: set) -> None:
        # Called by ToolCallRecorder on every on_tool_end event — saves immediately, not buffered
        for msg in getattr(action, "message_log", []):
            # Deduplicate: one LLM response may trigger N parallel calls sharing the same AIMessage
            if id(msg) not in seen and isinstance(msg, AIMessage):
                seen.add(id(msg))
                tool_calls = msg.tool_calls or msg.additional_kwargs.get("tool_calls", [])
                if tool_calls:
                    add_message(self._make_message(
                        "assistant",
                        json.dumps(
                            {"content": msg.content if isinstance(msg.content, str) else "", "tool_calls": tool_calls},
                            ensure_ascii=False),
                        metadata={"type": "tool_call"},
                        created_at=start_ts,  # timestamp from on_agent_action for correct ordering
                    ))
        # Parse JSON observation to avoid double-encoding when the tool already returned a JSON string
        try:
            output = json.loads(observation)
        except (json.JSONDecodeError, TypeError):
            output = observation
        add_message(self._make_message(
            "tool",
            json.dumps({"output": output, "tool_call_id": getattr(action, "tool_call_id", "")}, ensure_ascii=False),
            created_at=end_ts,  # timestamp from on_tool_end keeps messages in execution order
        ))

    def get_system_prompt(self, assistant_obj, language, instruction_overwrite: str | None = None):

        # If run has prompt overwrite return it
        if instruction_overwrite:
            return instruction_overwrite

        prompt = self._select_prompt(assistant_obj, language)

        # sale_manager subassistant inherits the prompt of its parent assistant
        if (assistant_obj.assistant_type == AssistantType.SALE_MANAGER.value
                and assistant_obj.parent_id):
            parent = get_assistants_from_filter(assistant_id=assistant_obj.parent_id)
            if parent and parent.prompts:
                parent_prompt = self._select_prompt(parent, language)
                if prompt and parent_prompt:
                    # _select_prompt returns a fresh Prompt instance, mutation is safe
                    prompt.text = f"{prompt.text}\n\n{parent_prompt.text}"
                elif parent_prompt:
                    prompt = parent_prompt
            else:
                logger.warning(
                    f"Assistant {assistant_obj.assistant_id} has parent_id {assistant_obj.parent_id} "
                    f"but parent assistant or its prompts were not found"
                )

        return prompt

    def _select_prompt(self, assistant_obj, language):
        # If only one prompt inside
        if len(assistant_obj.prompts) == 1:
            return Prompt.from_db_data(assistant_obj.prompts[0])

        # Get prompts from assistant
        prompts = {}
        for obj in assistant_obj.prompts:
            obj = Prompt.from_db_data(obj)
            prompts[obj.language] = obj

        if not language:
            logger.warning(f"Assistant {assistant_obj.assistant_id} has no language {language}")
            return prompts.get(self.run.language)
        elif prompts.get(language):
            return prompts.get(language)
        else:
            logger.warning(f"Assistant {assistant_obj.assistant_id} has no language {language}")
            return prompts.get(self.run.language)

    def resolve_max_completion_tokens(self, max_completion_tokens) -> int:
        """
        Pick the output-token ceiling for this run.

        Priority: the run asked for it -> the assistant card asks for it -> the default.
        The run wins because it is the more specific request; the card exists so that one
        assistant can be given more room without touching every other assistant of the
        service. Reasoning models need that room: they spend output tokens on thinking,
        and with the shared 8192 they run out before writing the answer (CRM-5510).

        The card value is validated at the API boundary (assistants/docs.py,
        validate.Range), so nothing is re-checked here.

        Args:
            max_completion_tokens: Value from the run, usually None — neuro sends only
                `assistant_id`, so `runs.max_completion_tokens` stays empty.

        Returns:
            int: The ceiling to hand to the provider.
        """
        return (
            max_completion_tokens
            or self.assistant.max_completion_tokens
            or DEFAULT_MAX_COMPLETION_TOKENS
        )

    def build_chat_model(self, model, temperature, top_p, max_completion_tokens):
        max_tokens = self.resolve_max_completion_tokens(max_completion_tokens)
        # gemini goes direct to Google (native tool-calling); everything else via Neuro
        if self.assistant.provider == "gemini":
            return ChatGoogleGenerativeAI(
                model=model or self.assistant.model,
                google_api_key=GEMINI_TOKEN.get(),
                callbacks=[
                    DebugHandler(),
                    NeuroUsageLogger(
                        service=self.assistant.provider,
                        model=model or self.assistant.model,
                        project_id=projectId.get(),
                        config={
                            "assistant_id": self.assistant.assistant_id,
                            "run_id": self.run.run_id,
                            "thread_id": self.thread.thread_id,
                        },
                    ),
                ],
                temperature=temperature or self.assistant.temperature,
                top_p=top_p or None,
                max_output_tokens=max_tokens,
            )
        return NeuroChatModel(
            provider=self.assistant.provider,
            callbacks=[DebugHandler()],
            model=model or self.assistant.model,
            temperature=temperature or self.assistant.temperature,
            top_p=top_p or None,
            max_tokens=max_tokens,
        )

    def initialize_llm_assistant_from_assistant(
            self,
            assistant_id: str,
            model: str,
            language=None,
            instructions=None,
            using_tools=None,
            temperature: float = None,
            top_p: float = 1,
            max_completion_tokens=None,
            message_history=None,
            additional_instructions=""
    ) -> Dict:
        """
        Initialize LLM agent with chat history and tool calling capabilities.

        Args:
            assistant_id (str): id of the assistant for rescedule
            model (str): OpenAI model name to use
            language(str): language code for prompt
            instructions (str, optional): System instructions for the agent
            using_tools (str, optional): List of tools that must be used
            temperature (float, optional): Sampling temperature (0-2)
            top_p (float): Nucleus sampling parameter (0-1)
            max_completion_tokens (int, optional): Maximum tokens in response
            message_history (list, optional): Previous chat messages
            additional_instructions (str): Extra system instructions to append

        Returns:
            Dict: Invoke configuration with session_id for chat history management.
                 Use this config when calling agent.invoke(input, config=config)
        """
        session_id = str(uuid.uuid4())
        memory = InMemoryChatMessageHistory(session_id=str(uuid.uuid4()))
        memory.add_messages(message_history)

        # Build prompt
        prompt = build_assistant_prompt(
            self.get_system_prompt(self.assistant, language, instructions).text,
            additional_instructions,
        )

        # LLM
        model = self.build_chat_model(model, temperature, top_p, max_completion_tokens)

        model_tools = get_tools_for_assistant(self.assistant)

        if using_tools:
            self.assistant.tools += using_tools
            self.assistant.tools = list(set(self.assistant.tools))
            model_tools += self.assistant.tools

        agent = create_tool_calling_agent(model, model_tools, prompt)

        agent_executor = AgentExecutor(
            agent=agent,
            tools=model_tools,
            stream_runnable=False,
            max_iterations=100,
            return_intermediate_steps=True,
        )

        self.llm_agent = RunnableWithMessageHistory(
            agent_executor,
            # This is needed because in most real world scenarios, a session id is needed
            # It isn't really used here because we are using a simple in memory ChatMessageHistory
            lambda session_id: memory,
            input_messages_key="input",
            history_messages_key="chat_history",
        )
        return {"configurable": {"session_id": session_id, "assistant_id": assistant_id}, "used_tools": self.run.tools}

    def initialize_llm_agent_from_assistant(
            self,
            model: str,
            language=None,
            instructions=None,
            using_tools=None,
            temperature: float = None,
            top_p: float = 1,
            max_completion_tokens=None,
            additional_instructions=""
    ) -> Dict:
        """
        Initialize LLM agent with chat history and tool calling capabilities.

        Args:
            assistant_id (str): id of the assistant for rescedule
            model (str): OpenAI model name to use
            language(str): language code for prompt
            instructions (str, optional): System instructions for the agent
            using_tools (str, optional): List of tools that must be used
            temperature (float, optional): Sampling temperature (0-2)
            top_p (float): Nucleus sampling parameter (0-1)
            max_completion_tokens (int, optional): Maximum tokens in response
            message_history (list, optional): Previous chat messages
            additional_instructions (str): Extra system instructions to append

        Returns:
            Dict: Invoke configuration with session_id for chat history management.
                 Use this config when calling agent.invoke(input, config=config)
        """
        # LLM
        model = self.build_chat_model(model, temperature, top_p, max_completion_tokens)
        model_tools = get_tools_for_assistant(self.assistant)
        # List of sub agents to use in the main agent
        subagents = []

        # Tool for summarization big tool calls
        tool_truncate = ToolCallTruncateMiddleware()

        # Get all sub agents to main agent pool
        for subagent_data in self.assistant.subagents:
            subagent_data: AssistantModel
            sub_assistant_obj = Assistant.get_assistant_from_id(subagent_data.assistant_id)
            subagent_system_prompt = self.get_system_prompt(sub_assistant_obj, language, instructions).text
            subagents_tools = get_tools_for_assistant(self.assistant)
            subagent_obj = {
                "name": sub_assistant_obj.name,
                "description": sub_assistant_obj.description,
                "system_prompt": subagent_system_prompt,
                "tools": subagents_tools,
                "middleware": [tool_truncate],
            }
            subagents.append(subagent_obj)

        # Create custom deep agent with subagents as tools
        self.llm_agent = custom_create_deep_agent(
            model=model,
            system_prompt=self.get_system_prompt(self.assistant, language, instructions).text +
                          additional_instructions.replace("{", "{{").replace("}", "}}"),
            subagents=subagents,
            tools=model_tools,
            middleware=[
                tool_truncate
            ]
        )

        return {"used_tools": model_tools}
