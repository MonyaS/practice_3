from __future__ import annotations

from datetime import datetime

from langchain_core.agents import AgentAction
from langchain_core.callbacks import BaseCallbackHandler
from itstep_logger import get_logger

log = get_logger()


class GeminiPricing:
    """
    Pricing for:
    gemini-3.1-pro-preview
    gemini-3.1-pro-preview-customtools
    """

    INPUT_UNDER_200K = 2.00 / 1_000_000
    INPUT_OVER_200K = 4.00 / 1_000_000

    OUTPUT_UNDER_200K = 12.00 / 1_000_000
    OUTPUT_OVER_200K = 18.00 / 1_000_000

    CACHE_UNDER_200K = 0.20 / 1_000_000
    CACHE_OVER_200K = 0.40 / 1_000_000

    @classmethod
    def calculate(
            cls,
            input_tokens: int,
            output_tokens: int,
            cached_tokens: int = 0,
    ) -> dict:
        over_200k = input_tokens > 200_000

        if over_200k:
            input_rate = cls.INPUT_OVER_200K
            output_rate = cls.OUTPUT_OVER_200K
            cache_rate = cls.CACHE_OVER_200K
        else:
            input_rate = cls.INPUT_UNDER_200K
            output_rate = cls.OUTPUT_UNDER_200K
            cache_rate = cls.CACHE_UNDER_200K

        input_cost = (input_tokens - cached_tokens) * input_rate
        output_cost = output_tokens * output_rate
        cache_cost = cached_tokens * cache_rate

        return {
            "input_cost": input_cost,
            "output_cost": output_cost,
            "cache_cost": cache_cost,
            "total_cost": input_cost + output_cost + cache_cost,
        }


class DebugHandler(BaseCallbackHandler):
    def __init__(self) -> None:
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_cached_tokens = 0

        self.total_cost = 0.0
        self.total_input_cost = 0.0
        self.total_output_cost = 0.0
        self.total_cache_cost = 0.0

        self.total_requests = 0

    def on_llm_start(self, serialized: dict, prompts: list, **kwargs) -> None:
        self.total_requests += 1

    def on_llm_end(self, response, **kwargs) -> None:
        generations = response.generations[0][0]
        usage = getattr(generations.message, "usage_metadata", {}) or {}

        input_tokens = usage.get("input_tokens", 0)
        output_tokens = usage.get("output_tokens", 0)
        cached_tokens = usage.get("input_token_details", {}).get("cache_read", 0)

        pricing = GeminiPricing.calculate(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached_tokens,
        )

        self.total_input_tokens += input_tokens - cached_tokens
        self.total_output_tokens += output_tokens
        self.total_cached_tokens += cached_tokens

        self.total_input_cost += pricing["input_cost"]
        self.total_output_cost += pricing["output_cost"]
        self.total_cache_cost += pricing["cache_cost"]
        self.total_cost += pricing["total_cost"]

        finish_reason = (
            getattr(generations.message, "response_metadata", {}).get("finish_reason")
            or getattr(generations, "generation_info", {}).get("finish_reason")
            or "unknown"
        )

        lines: list[str] = [f"LLM REQUEST #{self.total_requests}", ""]

        lines.append(f"Stop reason: {finish_reason}")

        lines.append("\n--- LLM RESPONSE ---")
        content = getattr(generations.message, "content", None)
        if content:
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict):
                        text = part.get("text")
                        if text:
                            lines.append(text)
                    else:
                        lines.append(str(part))
            else:
                lines.append(str(content))
        else:
            lines.append("No text response")

        lines.append("\n--- MODEL TOOL CALLS ---")
        tool_calls = getattr(generations.message, "tool_calls", [])
        if not tool_calls:
            lines.append("No tool calls")
        else:
            for idx, call in enumerate(tool_calls, 1):
                lines.append(f"Tool Call #{idx}  name={call.get('name')}  args={call.get('args')}")

        lines.append("\n--- SESSION TOTALS ---")
        lines.append(f"Total input tokens:   {self.total_input_tokens:,}")
        lines.append(f"Total cached tokens:  {self.total_cached_tokens:,}")
        lines.append(f"Total output tokens:  {self.total_output_tokens:,}")
        lines.append(f"Total input cost:     ${self.total_input_cost:.6f}")
        lines.append(f"Total cache cost:     ${self.total_cache_cost:.6f}")
        lines.append(f"Total output cost:    ${self.total_output_cost:.6f}")
        lines.append("-" * 40)
        lines.append(f"TOTAL SESSION COST:   ${self.total_cost:.6f}")

        log.debug("\n".join(lines))


class ToolCallRecorder(BaseCallbackHandler):
    """Captures agent tool calls and forwards them to a save callback in real time.

    Must be passed via config["callbacks"] on agent.invoke() — model-level callbacks
    (ChatGoogleGenerativeAI callbacks=[...]) do not receive on_agent_action / on_tool_end
    because those are agent-level events, not LLM-level.
    """

    def __init__(self, on_step) -> None:
        # on_step(action, start_ts, observation, end_ts, seen_ids) — called once per tool completion
        self._on_step = on_step
        self._pending: list[tuple[AgentAction, float]] = []
        # Shared set passed to on_step to deduplicate AIMessages across parallel tool calls
        self._seen: set[int] = set()

    def on_agent_action(self, action: AgentAction, **kwargs) -> None:
        # Record the action and the timestamp when the LLM decided to call this tool
        self._pending.append((action, datetime.now().timestamp()))

    def on_tool_end(self, output: str, **kwargs) -> None:
        # FIFO pairing: each tool result matches the earliest pending action
        if self._pending:
            action, start_ts = self._pending.pop(0)
            self._on_step(action, start_ts, str(output), datetime.now().timestamp(), self._seen)
