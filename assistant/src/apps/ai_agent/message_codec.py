from __future__ import annotations

import json

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

from apps.ai_agent.agent_loop import text_of

SUMMARY_TYPE = "summary"
TOOL_CALL_TYPE = "tool_call"


def row_type(row) -> str | None:
    return row.metadata.get("type") if isinstance(row.metadata, dict) else None


def rows_to_messages(rows) -> list[BaseMessage]:
    """Persisted message rows -> langchain messages. Tool calls and tool results are restored, not flattened."""
    messages: list[BaseMessage] = []
    for row in rows:
        if row.role == "user":
            messages.append(HumanMessage(content=row.content))
        elif row.role == "assistant":
            if row_type(row) == TOOL_CALL_TYPE:
                data = json.loads(row.content)
                messages.append(
                    AIMessage(
                        content=data.get("content", ""),
                        tool_calls=data.get("tool_calls", []),
                    )
                )
            else:
                messages.append(AIMessage(content=row.content))
        elif row.role == "tool":
            data = json.loads(row.content)
            output = data["output"]
            # output may be a parsed JSON object when the tool returned structured data
            if not isinstance(output, str):
                output = json.dumps(output, ensure_ascii=False)
            messages.append(
                ToolMessage(content=output, tool_call_id=data["tool_call_id"])
            )
    return messages


def close_dangling_calls(messages: list[BaseMessage]) -> list[BaseMessage]:
    """A paused (requires_action) tool call followed by a new user turn would break the provider's
    history rules: answer every unanswered tool call that is not the very last thing in the history."""
    result: list[BaseMessage] = []
    for i, message in enumerate(messages):
        result.append(message)
        if isinstance(message, AIMessage) and message.tool_calls:
            answered = set()
            followed_by_turn = False
            for following in messages[i + 1 :]:
                if not isinstance(following, ToolMessage):
                    followed_by_turn = True
                    break
                answered.add(following.tool_call_id)
            if followed_by_turn:
                for call in message.tool_calls:
                    if call["id"] not in answered:
                        result.append(
                            ToolMessage(
                                content="Not executed: superseded by a new user message.",
                                tool_call_id=call["id"],
                                name=call["name"],
                            )
                        )
    return result


def message_to_row(message: BaseMessage) -> tuple[str, str, dict | None]:
    """langchain message -> (role, content, metadata) of a `messages` row."""
    if isinstance(message, ToolMessage):
        output = message.content
        if isinstance(output, str):
            try:  # avoid double encoding when the tool already returned JSON
                output = json.loads(output)
            except json.JSONDecodeError:
                pass
        content = json.dumps(
            {"output": output, "tool_call_id": message.tool_call_id}, ensure_ascii=False
        )
        return "tool", content, None
    if isinstance(message, AIMessage) and message.tool_calls:
        content = json.dumps(
            {"content": text_of(message), "tool_calls": message.tool_calls},
            ensure_ascii=False,
        )
        return "assistant", content, {"type": TOOL_CALL_TYPE}
    return "assistant", text_of(message), None
