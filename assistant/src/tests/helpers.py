from __future__ import annotations

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable
from langchain_core.tools import StructuredTool


class ScriptedModel(GenericFakeChatModel):
    """Fake chat model that plays a scripted list of AIMessages and records every request it receives."""

    seen: list = []  # noqa: RUF012  (pydantic field, per-instance)

    def bind_tools(self, tools, **kwargs) -> Runnable:
        return self

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(list(messages))
        return super()._generate(messages, *args, **kwargs)


def scripted(*replies: AIMessage) -> ScriptedModel:
    return ScriptedModel(messages=iter(replies), seen=[])


class BrokenModel(GenericFakeChatModel):
    """A model whose provider call always raises (a real failure, unlike an exhausted script)."""

    def bind_tools(self, tools, **kwargs) -> Runnable:
        return self

    def _generate(self, messages, *args, **kwargs):
        raise RuntimeError("provider exploded")


def broken() -> BrokenModel:
    return BrokenModel(messages=iter(()))


def tool_call(
    name: str, args: dict, call_id: str = "call_1", tokens: int = 10
) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id}],
        usage_metadata={
            "input_tokens": tokens,
            "output_tokens": 0,
            "total_tokens": tokens,
        },
    )


def answer(text: str, tokens: int = 10) -> AIMessage:
    return AIMessage(
        content=text,
        usage_metadata={
            "input_tokens": tokens,
            "output_tokens": 0,
            "total_tokens": tokens,
        },
    )


class Counter:
    def __init__(self) -> None:
        self.calls = 0


def read_tool(
    counter: Counter | None = None, reply: str = "42", name: str = "lookup"
) -> StructuredTool:
    counter = counter or Counter()

    def lookup(query: str) -> str:
        """Read-only lookup."""
        counter.calls += 1
        return reply

    return StructuredTool.from_function(
        lookup, name=name, description="Read-only lookup."
    )


def side_effect_tool(counter: Counter, name: str = "send_money") -> StructuredTool:
    def send_money(to: str, amount: int) -> str:
        """Moves money (a side effect)."""
        counter.calls += 1
        return f"sent {amount} to {to}"

    return StructuredTool.from_function(
        send_money,
        name=name,
        description="Moves money.",
        metadata={"side_effect": True},
    )


def make_assistant(client, auth, tools=None, name="tester") -> str:
    response = client.post(
        "/assistants",
        headers=auth,
        json={
            "provider": "openai",
            "model": "fake-model",
            "name": name,
            "prompts": [
                {
                    "language": "en",
                    "text": "You are a test assistant. Today is {current_date}.",
                }
            ],
            "tools": tools or [],
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


def make_thread(client, auth, text="hello", metadata=None) -> str:
    response = client.post(
        "/threads",
        headers=auth,
        json={
            "messages": [{"role": "user", "content": text}],
            "metadata": metadata or {},
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


def run_agent(client, auth, thread_id, assistant_id, **extra):
    response = client.post(
        f"/threads/{thread_id}/runs",
        headers=auth,
        json={"assistant_id": assistant_id, **extra},
    )
    return response


def thread_rows(client, auth, thread_id, technical: bool = True) -> list[dict]:
    query = "?order=asc&technical_messages=1" if technical else "?order=asc"
    return client.get(f"/threads/{thread_id}/messages{query}", headers=auth).json()[
        "data"
    ]
