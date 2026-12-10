from __future__ import annotations

from langchain_core.tools import StructuredTool

# Demo fixture for exercising the confirm/idempotency gate with a real tool call.
# In-memory on purpose: not a DB table, resets on process restart.
ORDERS: dict[str, dict[str, str]] = {
    "DEMO-001": {"status": "pending", "item": "Notebook"},
    "DEMO-002": {"status": "pending", "item": "Headphones"},
    "DEMO-003": {"status": "shipped", "item": "Keyboard"},
}


def cancel_demo_order(order_id: str) -> str:
    order = ORDERS.get(order_id)
    if order is None:
        return f"Order {order_id} not found."
    if order["status"] == "cancelled":
        return f"Order {order_id} is already cancelled."
    if order["status"] != "pending":
        return f"Order {order_id} cannot be cancelled: status is '{order['status']}'."
    order["status"] = "cancelled"
    return f"Order {order_id} ({order['item']}) has been cancelled."


cancel_demo_order_tool = StructuredTool.from_function(
    cancel_demo_order,
    name="cancel_demo_order",
    description="DEMO/MOCK action: cancel a demo order by its id (e.g. DEMO-001). "
    "It changes state, so the user is asked to confirm before it runs. Not a real order system.",
    metadata={"side_effect": True},
)
