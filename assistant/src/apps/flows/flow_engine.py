from types import SimpleNamespace
from typing import Optional, TypedDict

from itstep_logger import get_logger
from langchain_classic.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langgraph.graph import StateGraph, END

from apps.ai_agent.neuro_chat_model import NeuroChatModel
from apps.ai_agent.tools.utils import get_tools_for_assistant
from apps.flows.sql_service import (
    get_chat_history,
    get_initial_stage,
    get_stage,
    get_thread_stage_id,
    get_transitions_for_stage,
    set_thread_stage,
)

log = get_logger()

ROUTER_PROMPT = """You are a dialogue flow router.
The conversation is currently on stage "{stage_name}".
Possible transitions (id: condition):
{conditions}

Look at the conversation history and the latest user message.
If exactly one condition is satisfied, reply with ONLY its id.
If no condition is satisfied, reply with ONLY the word NONE."""


class FlowState(TypedDict):
    thread_id: str
    user_input: str
    stage: dict
    transitioned_from: Optional[str]
    response: str


def parse_transition_choice(reply: str, transitions: list[dict]) -> Optional[dict]:
    """Pick the transition whose id appears in the router reply, None otherwise."""
    reply = (reply or "").strip()
    for transition in transitions:
        if transition["id"] in reply:
            return transition
    return None


def _history_messages(thread_id: str) -> list:
    messages = []
    for item in get_chat_history(thread_id):
        cls = HumanMessage if item["role"] == "user" else AIMessage
        messages.append(cls(content=item["content"]))
    return messages


class FlowEngine:
    """Runs one conversation turn of a stage flow on LangGraph.

    Graph: router (AI decides whether a transition condition is met and
    moves the thread to the next stage) -> stage agent (answers the user
    with the stage prompt and stage tools).
    """

    def __init__(self, assistant):
        self.assistant = assistant
        self.graph = self._build_graph()

    def _make_model(self, temperature: float = None) -> NeuroChatModel:
        return NeuroChatModel(
            provider=self.assistant.provider,
            model=self.assistant.model,
            temperature=self.assistant.temperature if temperature is None else temperature,
            max_tokens=2048,
        )

    def _router_node(self, state: FlowState) -> dict:
        transitions = get_transitions_for_stage(state["stage"]["id"])
        if not transitions:
            return {"transitioned_from": None}

        conditions = "\n".join(f'{t["id"]}: {t["condition"]}' for t in transitions)
        messages = [
            SystemMessage(content=ROUTER_PROMPT.format(
                stage_name=state["stage"]["name"], conditions=conditions
            )),
            *_history_messages(state["thread_id"]),
            HumanMessage(content=state["user_input"]),
        ]
        reply = self._make_model(temperature=0).invoke(messages)
        chosen = parse_transition_choice(reply.content, transitions)
        if not chosen:
            return {"transitioned_from": None}

        next_stage = get_stage(chosen["to_stage_id"])
        if not next_stage:
            log.error(f"Flow transition {chosen['id']} points to missing stage {chosen['to_stage_id']}")
            return {"transitioned_from": None}

        set_thread_stage(state["thread_id"], next_stage["id"])
        log.info(f"Flow thread {state['thread_id']}: {state['stage']['id']} -> {next_stage['id']}")
        return {"stage": next_stage, "transitioned_from": state["stage"]["id"]}

    def _stage_node(self, state: FlowState) -> dict:
        stage = state["stage"]
        prompt = ChatPromptTemplate.from_messages([
            ("system", stage["prompt"].replace("{", "{{").replace("}", "}}")),
            MessagesPlaceholder(variable_name="chat_history"),
            ("user", "{input}"),
            ("placeholder", "{agent_scratchpad}"),
        ])
        tools = get_tools_for_assistant(SimpleNamespace(
            tools=stage["tools"], documents=None, vector_store_obj=None
        ))
        agent = create_tool_calling_agent(self._make_model(), tools, prompt)
        executor = AgentExecutor(agent=agent, tools=tools, stream_runnable=False, max_iterations=30)
        result = executor.invoke({
            "input": state["user_input"],
            "chat_history": _history_messages(state["thread_id"]),
        })
        return {"response": result["output"]}

    def _build_graph(self):
        graph = StateGraph(FlowState)
        graph.add_node("router", self._router_node)
        graph.add_node("stage_agent", self._stage_node)
        graph.set_entry_point("router")
        graph.add_edge("router", "stage_agent")
        graph.add_edge("stage_agent", END)
        return graph.compile()

    def run(self, thread_id: str, user_input: str) -> FlowState:
        stage_id = get_thread_stage_id(thread_id)
        stage = get_stage(stage_id) if stage_id else None
        if not stage:
            stage = get_initial_stage(self.assistant.assistant_id)
            if not stage:
                raise ValueError("No initial stage configured for this assistant")
            set_thread_stage(thread_id, stage["id"])

        return self.graph.invoke({
            "thread_id": thread_id,
            "user_input": user_input,
            "stage": stage,
            "transitioned_from": None,
            "response": "",
        })
