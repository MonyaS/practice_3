from __future__ import annotations

from typing import Any

from mocks import override

CURRENCY_NAMES: dict[int, str] = {1: "USD", 2: "UAH", 3: "EUR"}

BALANCES: dict[str, list[dict[str, Any]]] = {
    "demo-user-1": [
        {
            "currency": 1,
            "value": 125.5,
            "debt": 0,
            "stat_info": "Доставлено 12 посилок",
        },
        {"currency": 2, "value": 0, "debt": -350.0, "stat_info": ""},
    ],
    # Another user: must never leak into the answers of the demo user.
    "demo-user-2": [
        {"currency": 1, "value": 9999.0, "debt": 0, "stat_info": "Чужий баланс"},
    ],
}


def get(sub: str) -> list[dict[str, Any]] | None:
    """Balances of the user, or None when there is no data for this sub."""
    return override("balances", BALANCES).get(sub)
