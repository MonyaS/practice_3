"""Static mock data for the MCP tools.

Every getter in this package goes through `override`, so the whole dataset can be
swapped by pointing `MCP_DATA_SOURCE` at a JSON file with the keys
`buyout_websites`, `orders`, `balances`, `packages` (same shape as the defaults).
"""

from __future__ import annotations

import json
from functools import cache
from typing import Any

from config import config

# The only "current user" the tools know: the server has no authorization.
DEMO_USER_SUB = "demo-user-1"


@cache
def load_data_source(path: str) -> dict[str, Any]:
    """Read and cache the JSON data file by its path."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def override(key: str, default: Any) -> Any:
    """Return `key` from the MCP_DATA_SOURCE file if it is set and has the key, else `default`."""
    path = config.MCP_DATA_SOURCE
    if not path:
        return default
    return load_data_source(path).get(key, default)
