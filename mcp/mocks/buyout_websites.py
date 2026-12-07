from __future__ import annotations

from mocks import override

WEBSITES: list[dict[str, str]] = [
    {"name": "Taobao", "country": "China"},
    {"name": "1688", "country": "China"},
    {"name": "Pinduoduo", "country": "China"},
    {"name": "Poizon", "country": "China"},
    {"name": "Weidian", "country": "China"},
    {"name": "JD com", "country": "China"},
    {"name": "Gmarket", "country": "Korea"},
    {"name": "Olive Young", "country": "Korea"},
    {"name": "Yes24", "country": "Korea"},
    {"name": "Naver", "country": "Korea"},
    {"name": "Atomy", "country": "Korea"},
    {"name": "Rakuten", "country": "Japan"},
    {"name": "Zozo Town", "country": "Japan"},
    {"name": "BicCamera", "country": "Japan"},
    {"name": "Yodobashi", "country": "Japan"},
    {"name": "Amazon.jp", "country": "Japan"},
]


def get_all() -> list[dict[str, str]]:
    """All websites available for the buyout service."""
    return override("buyout_websites", WEBSITES)
