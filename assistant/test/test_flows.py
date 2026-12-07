import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))


def _stub(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module


# Stub modules that pull DB/network connections at import time
_stub("apps.ai_agent.neuro_chat_model", NeuroChatModel=object)
_stub("apps.ai_agent.tools.utils", get_tools_for_assistant=lambda assistant: [])
_stub(
    "apps.flows.sql_service",
    get_chat_history=lambda thread_id, limit=20: [],
    get_initial_stage=lambda assistant_id: None,
    get_stage=lambda stage_id: None,
    get_thread_stage_id=lambda thread_id: None,
    get_transitions_for_stage=lambda stage_id: [],
    set_thread_stage=lambda thread_id, stage_id: None,
)

from apps.flows.flow_engine import parse_transition_choice  # noqa: E402

TRANSITIONS = [
    {"id": "trans_aaa", "to_stage_id": "stage_2", "condition": "user provided a phone number"},
    {"id": "trans_bbb", "to_stage_id": "stage_3", "condition": "user refused to share the phone"},
]


def test_picks_transition_by_id():
    assert parse_transition_choice("trans_bbb", TRANSITIONS)["to_stage_id"] == "stage_3"


def test_picks_transition_from_noisy_reply():
    assert parse_transition_choice("The answer is: trans_aaa.", TRANSITIONS)["id"] == "trans_aaa"


def test_none_reply_means_stay():
    assert parse_transition_choice("NONE", TRANSITIONS) is None


def test_empty_and_garbage_mean_stay():
    assert parse_transition_choice("", TRANSITIONS) is None
    assert parse_transition_choice(None, TRANSITIONS) is None
    assert parse_transition_choice("trans_zzz", TRANSITIONS) is None
