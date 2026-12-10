"""Tests for the mock-backed tools and the RAG search tool."""

import json

import httpx
import pytest

import rag_client
from config import config
from mocks import DEMO_USER_SUB, balances, orders, packages
from tools import (
    GetAllBuyoutWebsitesServices,
    GetOrderInformationServices,
    GetPackageListServices,
    GetUserBalanceServices,
    VectorSearch,
    get_packages_list,
    get_user_balance,
)
from tools.get_all_buyout_websites import GetAllBuyoutWebsitesInput
from tools.get_order_information import GetOrderInformationInput
from tools.get_packages_list import GetPackageListInput
from tools.get_user_balance import GetUserBalanceInput
from tools.search_in_knowledge_base import VectorSearchInput

OTHER_SUB = "demo-user-2"

MINE = {
    "in_warehouse": "MGRMY1000000001CN",
    "sent": "MGRMY1000000002CN",
    "arrived": "ROK2000000003KR",
    "mmpo": "MGRMY1000000004CN",
    "suspended_sent": "JPN3000000005JP",
    "suspended_not_sent": "MGRMY1000000006CN",
    "resumed": "ROK2000000007KR",
    "customs": "JPN3000000008JP",
    "disposal_not_sent": "MGRMY1000000009CN",
}


def present(text: str) -> set[str]:
    return {name for name, track in MINE.items() if track in text}


# --- mocks ------------------------------------------------------------------


def test_balances_and_packages_are_per_sub_and_disjoint():
    assert balances.get(DEMO_USER_SUB) != balances.get(OTHER_SUB)
    assert balances.get("nobody") is None

    mine = {p["trackNumber"] for p in packages.list_for(DEMO_USER_SUB, 50)}
    other = {p["trackNumber"] for p in packages.list_for(OTHER_SUB, 50)}
    assert mine and other and not (mine & other)
    assert packages.list_for("nobody", 50) == []
    assert len(packages.list_for(DEMO_USER_SUB, 2)) == 2


def test_schemas_do_not_accept_identity():
    for model in (GetUserBalanceInput, GetPackageListInput):
        assert "user_id" not in model.model_fields
        assert "sub" not in model.model_fields


# --- get_user_balance -------------------------------------------------------


@pytest.mark.asyncio
async def test_balance_is_always_demo_user():
    result = await GetUserBalanceServices().run_tool(GetUserBalanceInput())

    assert "125.5 USD" in result
    assert "-350.0 UAH" in result
    assert "9999" not in result


@pytest.mark.asyncio
async def test_balance_unavailable_for_unknown_sub(monkeypatch):
    monkeypatch.setattr(get_user_balance, "DEMO_USER_SUB", "nobody")

    result = await GetUserBalanceServices().run_tool(GetUserBalanceInput())

    assert "недоступна" in result


@pytest.mark.asyncio
async def test_balance_for_other_sub_differs_and_is_disjoint(monkeypatch):
    mine = await GetUserBalanceServices().run_tool(GetUserBalanceInput())
    monkeypatch.setattr(get_user_balance, "DEMO_USER_SUB", OTHER_SUB)

    other = await GetUserBalanceServices().run_tool(GetUserBalanceInput())

    assert "9999.0 USD" in other and "125.5" not in other
    assert "9999" not in mine and "9999.0 USD" not in mine


# --- get_packages_list ------------------------------------------------------


@pytest.mark.asyncio
async def test_packages_only_demo_user():
    result = await GetPackageListServices().run_tool(GetPackageListInput())

    assert present(result) == set(MINE)
    assert "MGRMY9000000001CN" not in result and "ROK9000000002KR" not in result


@pytest.mark.asyncio
async def test_packages_not_found_for_unknown_sub(monkeypatch):
    monkeypatch.setattr(get_packages_list, "DEMO_USER_SUB", "nobody")

    result = await GetPackageListServices().run_tool(GetPackageListInput())

    assert "не знайдено" in result


@pytest.mark.asyncio
async def test_packages_for_other_sub_differs_and_is_disjoint(monkeypatch):
    monkeypatch.setattr(get_packages_list, "DEMO_USER_SUB", OTHER_SUB)

    result = await GetPackageListServices().run_tool(GetPackageListInput())

    assert "MGRMY9000000001CN" in result and "ROK9000000002KR" in result
    assert present(result) == set()


@pytest.mark.parametrize(
    "status_filter, expected",
    [
        # status 23 with sendingDate is excluded from the warehouse, without it - kept
        ("In Warehouse", {"in_warehouse", "suspended_not_sent"}),
        ("In Ukraine", {"arrived", "mmpo", "customs"}),
        ("Arrived at the delivery department", {"arrived"}),
        ("On Customs", {"customs"}),
        # 23 without sendingDate, 24/34 without sendingDate are not in transit yet
        ("In Transit", {"sent", "mmpo", "suspended_sent", "resumed", "customs"}),
    ],
)
@pytest.mark.asyncio
async def test_packages_status_filter(status_filter, expected):
    result = await GetPackageListServices().run_tool(
        GetPackageListInput(package_status_filter=status_filter)
    )

    assert present(result) == expected


@pytest.mark.asyncio
async def test_packages_country_filter():
    result = await GetPackageListServices().run_tool(
        GetPackageListInput(country_name="Korea")
    )

    assert present(result) == {"arrived", "resumed"}


# --- get_order_information --------------------------------------------------


@pytest.mark.parametrize(
    "track, marker",
    [
        ("MGRMY3003488817YQ", "Посилка MGRMY3003488817YQ"),  # parcel
        (
            "JT5409748311775",
            "Посилка MGRMY3003488817YQ",
        ),  # product track inside a parcel
        ("78554450697356", "Статус товару 78554450697356"),  # product order
        ("ORD-0000123456", "Замовлення на викуп ORD-0000123456"),  # buyout
        ("PC-123456", "Замовлення на викуп PC-123456"),
    ],
)
@pytest.mark.asyncio
async def test_order_information_finds_all_types(track, marker):
    result = await GetOrderInformationServices().run_tool(
        GetOrderInformationInput(track_number=track)
    )

    assert marker in result


@pytest.mark.asyncio
async def test_order_information_unknown_track():
    result = await GetOrderInformationServices().run_tool(
        GetOrderInformationInput(track_number="UNKNOWN123")
    )

    assert "не знайдено" in result
    assert orders.find("UNKNOWN123") is None


# --- get_all_buyout_websites ------------------------------------------------


@pytest.mark.asyncio
async def test_buyout_websites_grouped_by_country():
    result = await GetAllBuyoutWebsitesServices().run_tool(GetAllBuyoutWebsitesInput())

    assert (
        result.index("🌍 China:")
        < result.index("🌍 Japan:")
        < result.index("🌍 Korea:")
    )
    assert "Taobao" in result and "Rakuten" in result and "Naver" in result
    assert "Загалом доступно 16 сайтів" in result


# --- MCP_DATA_SOURCE --------------------------------------------------------


@pytest.mark.asyncio
async def test_data_source_overrides_mocks(tmp_path, monkeypatch):
    data = tmp_path / "data.json"
    data.write_text(
        json.dumps(
            {
                "buyout_websites": [{"name": "OnlyShop", "country": "Japan"}],
                "balances": {DEMO_USER_SUB: [{"currency": 3, "value": 7, "debt": 0}]},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "MCP_DATA_SOURCE", str(data))

    sites = await GetAllBuyoutWebsitesServices().run_tool(GetAllBuyoutWebsitesInput())
    balance = await GetUserBalanceServices().run_tool(GetUserBalanceInput())
    packs = await GetPackageListServices().run_tool(GetPackageListInput())

    assert "OnlyShop" in sites and "Taobao" not in sites
    assert "7 EUR" in balance
    assert "MGRMY1000000001CN" in packs, (
        "keys absent from the file fall back to defaults"
    )


# --- search_in_knowledge_base -----------------------------------------------


@pytest.fixture
def rag_transport(monkeypatch):
    """Route rag_client's httpx.AsyncClient to a MockTransport; returns captured requests."""
    seen: list[httpx.Request] = []
    state = {"status": 200}
    real_client = httpx.AsyncClient

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(state["status"], json={"result": "chunk text"})

    monkeypatch.setattr(
        rag_client.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )
    return seen, state


@pytest.mark.asyncio
async def test_search_request_shape(rag_transport):
    seen, _ = rag_transport

    result = await VectorSearch().run_tool(VectorSearchInput(query="return address"))

    assert result == "chunk text"
    (request,) = seen
    assert request.method == "POST"
    assert request.url.path == "/knowledge_base/test-kb/search"
    assert request.headers["Authorization"] == f"Bearer {config.RAG_API_TOKEN}"
    assert json.loads(request.content) == {"query": "return address", "limit": 3}


@pytest.mark.asyncio
async def test_search_sends_score_threshold_and_drops_none(rag_transport):
    seen, _ = rag_transport

    await VectorSearch().run_tool(
        VectorSearchInput(query="q", limit=None, score_threshold=0.5)
    )

    body = json.loads(seen[0].content)
    assert body == {"query": "q", "score_threshold": 0.5}
    assert "rerank" not in body


@pytest.mark.parametrize("status", [404, 500])
@pytest.mark.asyncio
async def test_search_http_error_becomes_error_string(rag_transport, status):
    _, state = rag_transport
    state["status"] = status

    result = await VectorSearch().run_tool(VectorSearchInput(query="q"))

    assert isinstance(result, str)
    assert str(status) in result and "search_in_knowledge_base" in result


@pytest.mark.asyncio
async def test_search_no_hits_returns_explicit_message(monkeypatch):
    async def empty_search(query: str, limit: int | None, score_threshold: float | None) -> str:
        return ""

    monkeypatch.setattr(rag_client, "search", empty_search)

    result = await VectorSearch().run_tool(VectorSearchInput(query="q"))

    assert result == "Нічого релевантного не знайдено."
