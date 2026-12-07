from copy import deepcopy

from langchain.agents.middleware.types import AgentMiddleware
from langchain.messages import AIMessage
from langgraph.graph.message import RemoveMessage


class ToolCallTruncateMiddleware(AgentMiddleware):
    def __init__(
            self,
            tool_arg_limit: int = 500,
            tool_call_size_limit: int = 2000,
    ):
        super().__init__()
        self.tool_arg_limit = tool_arg_limit
        self.tool_call_size_limit = tool_call_size_limit

    def _tool_call_size(self, message: AIMessage) -> int:
        """Estimate size of tool_calls payload"""
        total = 0

        for call in (message.tool_calls or []):
            total += len(str(call.get("name", "")))

            for v in (call.get("args", {}) or {}).values():
                total += len(str(v))

        return total

    def _truncate_value(self, value: str, limit: int = 500) -> str:
        value = str(value)
        if len(value) <= limit:
            return value
        return value[:20] + f"...<{len(value)} chars>..."

    def _build_tool_summary(self, message: AIMessage) -> str:
        summaries = []

        for call in (message.tool_calls or []):
            name = call.get("name", "unknown")

            args_parts = []
            for arg, value in (call.get("args", {}) or {}).items():
                args_parts.append(
                    f"{arg}={self._truncate_value(value, self.tool_arg_limit)}"
                )

            summaries.append(f"{name}({', '.join(args_parts)})")

        return "Called tool: " + " | ".join(summaries)

    def before_model(self, state, runtime):

        remove_messages = [
            RemoveMessage(id=m.id)
            for m in state["messages"]
        ]

        new_messages = []

        for message in deepcopy(state["messages"]):

            if isinstance(message, AIMessage) and message.tool_calls:

                size = self._tool_call_size(message)

                if size > self.tool_call_size_limit:
                    summary_text = self._build_tool_summary(message)

                    message = AIMessage(
                        content=summary_text,
                        tool_calls=[],
                        additional_kwargs={},
                        response_metadata=message.response_metadata or {},
                    )

            new_messages.append(message)

        return {
            "messages": remove_messages + new_messages
        }
