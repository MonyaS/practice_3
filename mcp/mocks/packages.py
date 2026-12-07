from __future__ import annotations

from typing import Any

from mocks import override


def item(
    track: str,
    status_id: int,
    status_name: str,
    country: str,
    sending_date: str | None = None,
) -> dict[str, Any]:
    """Build a shipment list item in the raw (API-boundary) shape."""
    return {
        "trackNumber": track,
        "status": {"id": status_id, "name": status_name},
        "sendingDate": sending_date,
        "packages": [{"warehouse": {"country": {"name": country}}}],
    }


PACKAGES: dict[str, list[dict[str, Any]]] = {
    "demo-user-1": [
        item("MGRMY1000000001CN", 5, "Очікує відправки", "China"),
        item("MGRMY1000000002CN", 6, "Відправлений", "China", "2026-11-20"),
        item(
            "ROK2000000003KR",
            13,
            "Прийнято підрозділом доставки",
            "Korea",
            "2026-11-18",
        ),
        item("MGRMY1000000004CN", 22, "Прийнято ММПО", "China", "2026-11-19"),
        item("JPN3000000005JP", 23, "Доставка призупинена", "Japan", "2026-11-17"),
        item("MGRMY1000000006CN", 23, "Доставка призупинена", "China"),
        item("ROK2000000007KR", 24, "Доставка відновлена", "Korea", "2026-11-16"),
        item("JPN3000000008JP", 27, "Митне оформлення", "Japan", "2026-11-15"),
        item("MGRMY1000000009CN", 34, "Утилізація", "China"),
    ],
    # Another user with non-overlapping tracks.
    "demo-user-2": [
        item("MGRMY9000000001CN", 6, "Відправлений", "China", "2026-11-21"),
        item("ROK9000000002KR", 5, "Очікує відправки", "Korea"),
    ],
}


def list_for(sub: str, limit: int) -> list[dict[str, Any]]:
    """Raw shipment items of the user (filtering is done by the tool)."""
    return override("packages", PACKAGES).get(sub, [])[:limit]
