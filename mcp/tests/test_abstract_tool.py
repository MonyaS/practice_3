"""Tests for AbstractTool error catching, monitoring and description loading."""

import pytest
from pydantic import BaseModel

from performance import monitor_async_performance, performance_monitor
from tools import abstract_tool
from tools.abstract_tool import AbstractTool, catch_tool_errors, load_description


class Args(BaseModel):
    country_name: str
    limit: int | None = None


# Overrides of run_tool do not inherit the base decorators, so the stubs apply
# them the same way the real tools do.
class BrokenTool(AbstractTool):
    name = "broken_tool"

    @monitor_async_performance
    @catch_tool_errors
    async def run_tool(self, args: Args) -> str:
        raise ValueError("boom")


class WorkingTool(AbstractTool):
    name = "working_tool"

    @monitor_async_performance
    @catch_tool_errors
    async def run_tool(self, args: Args) -> str:
        return "ok"


@pytest.mark.asyncio
async def test_exception_becomes_error_string():
    """A raising tool returns a formatted error naming the tool and its params."""
    result = await BrokenTool().run_tool(Args(country_name="UA"))

    assert isinstance(result, str)
    assert "boom" in result
    assert "broken_tool" in result, "error must name the tool, not 'run'"
    assert "country_name" in result and "UA" in result
    assert "limit" not in result, "unset args are excluded"


@pytest.mark.asyncio
async def test_success_passes_through_and_is_monitored():
    """A working tool returns its value, and the call is recorded."""
    performance_monitor.reset_metrics()

    assert await WorkingTool().run_tool(Args(country_name="UA")) == "ok"
    assert performance_monitor.get_summary()["total_function_calls"] == 1
    assert performance_monitor.get_metrics("working_tool"), "metrics keyed by tool name"


def test_load_description_strips_front_matter(tmp_path, monkeypatch):
    (tmp_path / "demo.md").write_text(
        "---\nversion: 1.0.0\nchangelog:\n  - 1.0.0: init\n---\nDemo text\n\nsecond --- line\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(abstract_tool, "PROMPTS_DIR", tmp_path)

    assert load_description("demo") == "Demo text\n\nsecond --- line"


def test_load_description_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(abstract_tool, "PROMPTS_DIR", tmp_path)

    with pytest.raises(FileNotFoundError):
        load_description("nope")
