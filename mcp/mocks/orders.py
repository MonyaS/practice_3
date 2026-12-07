from __future__ import annotations

from typing import Any

from mocks import override

ORDERS: dict[str, list[dict[str, Any]]] = {
    # Parcels. Nested `packages[].trackNumber` are product track numbers.
    "shipments": [
        {
            "id": 1001,
            "trackNumber": "MGRMY3003488817YQ",
            "status": {"name": "Відправлений"},
            "address": {
                "recipientReprName": "Тарас Шевченко",
                "recipientReprAddress": "м. Київ, вул. Хрещатик, 1",
            },
            "expectedDate": "28.12.2026",
            "deliveryPrice": 42.5,
            "calculatedWeight": 3.4,
            "isPaid": True,
            "deliveryPath": {"name": "Авіа"},
            "packages": [
                {
                    "trackNumber": "JT5409748311775",
                    "warehouse": {"currency": {"name": "USD"}},
                    "products": [{"category": {"name": "Одяг"}}],
                }
            ],
            "tracking": [
                {
                    "eventCode": 505,
                    "eventDateTime": "2026-11-25 10:30:00",
                    "eventDescrDescrUA": "Надходження до міжнародного сортувального центру",
                    "eventCountryDescr": {"descrUA": "китай"},
                    "eventCityDescr": {"descrUA": "Гуанчжоу"},
                    "eventDetailDescr": {"descrUA": ""},
                }
            ],
        },
        {
            "id": 1002,
            "trackNumber": "MC0000000042",
            "status": {"name": "Комплектація"},
            "address": {},
            "packages": [],
            "tracking": [],
        },
    ],
    # Product orders (goods at the warehouse, not yet a parcel).
    "product_orders": [
        {
            "id": 2001,
            "trackNumber": "78554450697356",
            "description": "Дитяча куртка",
            "products": [{"category": {"name": "Одяг"}}],
            "totalPrice": 35.0,
            "weight": 0.0,
            "volumeWeight": 0.0,
            "hasBrand": False,
            "dateUpdatedStatus": "2026-11-20",
            "status": {"name": "Очікується", "description": ""},
            "warehouse": {"currency": {"name": "USD"}},
        },
        {
            "id": 2002,
            "trackNumber": "78965371448905",
            "description": "Кросівки",
            "products": [{"category": {"name": "Взуття"}}],
            "totalPrice": 80.0,
            "weight": 1.2,
            "volumeWeight": 2.1,
            "hasBrand": True,
            "dateUpdatedStatus": "2026-11-22",
            "status": {"name": "На складі", "description": "Товар прийнято на склад"},
            "warehouse": {"currency": {"name": "USD"}},
        },
    ],
    # Buyout requests (ORD-..., PC-...).
    "buyouts": [
        {
            "number": "ORD-0000123456",
            "description": "Викуп з Taobao",
            "requestDate": "2026-11-10",
            "value": 120.0,
            "status": 1,
            "statusDisplayName": "Очікує підтвердження",
            "dateUpdatedStatus": "2026-11-12",
            "warehouse": {"currency": {"name": "USD"}},
            "items": [
                {
                    "description": "Бездротові навушники",
                    "qty": 2,
                    "statusDisplayName": "Очікує викупу",
                    "trackNumber": "В очікуванні",
                    "category": {"name": "Електроніка"},
                }
            ],
        },
        {
            "number": "PC-123456",
            "description": "Викуп за посиланням",
            "requestDate": "2026-11-05",
            "value": 60.0,
            "status": 3,
            "statusDisplayName": "Викуплено",
            "dateUpdatedStatus": "2026-11-08",
            "warehouse": {"currency": {"name": "USD"}},
            "items": [],
        },
    ],
}


def find(track_number: str) -> dict[str, Any] | None:
    """Find an order by track number: parcel -> product in a parcel -> product order -> buyout.

    Returns `{"type": "shipment" | "product_order" | "buyout", "data": {...}}` or None.
    """
    data = override("orders", ORDERS)

    for shipment in data.get("shipments", []):
        if shipment.get("trackNumber") == track_number:
            return {"type": "shipment", "data": shipment}
    for shipment in data.get("shipments", []):
        if any(
            p.get("trackNumber") == track_number for p in shipment.get("packages", [])
        ):
            return {"type": "shipment", "data": shipment}
    for order in data.get("product_orders", []):
        if order.get("trackNumber") == track_number:
            return {"type": "product_order", "data": order}
    for buyout in data.get("buyouts", []):
        if buyout.get("number") == track_number:
            return {"type": "buyout", "data": buyout}
    return None
