"""Tests for prompts/tools/*.md and the set of registered tools."""

import re
from pathlib import Path

import pytest

import server

TOOL_NAMES = {
    "calculate_chargeable_weight",
    "get_all_buyout_websites",
    "get_order_information",
    "get_user_balance",
    "get_packages_list",
    "search_in_knowledge_base",
}

DELETED_TOOLS = [
    "get_currency_exchange_rate",
    "get_buyout_request_status",
    "check_website_collaboration",
    "calculate_tax_for_direct_price",
    "calculate_delivery_price",
    "get_user_id",
    "get_warehouse_addresses",
    "get_package_services",
    "handle_non_conformity",
    "get_user_promocodes",
    "get_parcel_price_breakdown",
    "get_buyout_commission",
    "get_order_photos",
    "get_shipped_weight",
    "calculate_product_orders_weight",
    "get_unpaid_packages",
    "get_product_order_list",
    "search_category",
    "get_tariff_level_progress",
    "get_package_status",
    "get_buyout_request_list",
    "get_applied_services",
    "get_countries_delivery_options_and_terms",
]

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


@pytest.mark.parametrize("name", sorted(TOOL_NAMES))
def test_each_tool_has_prompt_with_version(name):
    text = (PROMPTS_DIR / "tools" / f"{name}.md").read_text(encoding="utf-8")

    assert text.startswith("---")
    assert re.search(r"^version: \d+\.\d+\.\d+$", text, re.MULTILINE)
    assert "changelog:" in text


def test_registered_tools_are_exactly_the_six():
    assert {tool.name for tool in server.TOOLS} == TOOL_NAMES
    assert len(server.TOOLS) == 6


def test_tools_package_exports_exactly_six():
    import tools

    assert len(tools.__all__) == 6
    assert {c.name for c in (getattr(tools, n) for n in tools.__all__)} == TOOL_NAMES


@pytest.mark.asyncio
async def test_list_tools_registers_exactly_the_six():
    listed = await server.ChatBotServer().server.list_tools()

    assert {t.name for t in listed} == TOOL_NAMES
    assert len(listed) == 6


def test_prompts_do_not_mention_deleted_tools():
    for path in PROMPTS_DIR.rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        for tool in DELETED_TOOLS:
            assert not re.search(rf"\b{tool}\b", text), f"{path.name} mentions {tool}"
