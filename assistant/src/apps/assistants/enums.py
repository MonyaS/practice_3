from __future__ import annotations

from enum import Enum


class AssistantType(str, Enum):
    SALE_MANAGER = "sale_manager"
    SEQUENTIAL_FLOW = "sequential_flow"
