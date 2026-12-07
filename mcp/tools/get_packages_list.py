from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import BaseModel, Field

from logger import logger
from mocks import DEMO_USER_SUB, packages
from performance import monitor_async_performance
from tools.abstract_tool import AbstractTool, catch_tool_errors

COUNTRY_UK = {
    "China": "Китай",
    "Korea": "Південна Корея",
    "Japan": "Японія",
    "In Warehouse": "На складі",
}

STATUS_UK = {
    "In Warehouse": "На складі",
    "In Ukraine": "В Україні",
    "Arrived at the delivery department": "Прибула на відділення",
    "On Customs": "На митниці",
    "In Transit": "В дорозі",
}


class GetPackageListInput(BaseModel):
    package_status_filter: (
        Literal[
            "In Warehouse",
            "In Ukraine",
            "Arrived at the delivery department",
            "On Customs",
            "In Transit",
        ]
        | None
    ) = Field(
        default=None,
        description="Filter to show packages only with a specific status."
        "STATUS MAPPING (use these examples to determine the correct status):"
        '- "Які у мене посилки на складі в Китаї?" -> status="In Warehouse" country_name="China"'
        '- "Які посилки уже в Україні?" -> status="In Ukraine"'
        '- "Які посилки на відділенні?" / "неотримані посилки" -> status="Arrived at the delivery department"'
        '- "Які посилки на митниці?" -> status="On Customs"'
        '- "Які посилки в дорозі?" -> status="In Transit"'
        '- "покажи мої посилки" / "всі посилки" -> status=None (show ALL packages)'
        "",
    )
    limit: int = Field(
        default=50, description="The maximum number of packages to retrieve"
    )
    country_name: Literal["China", "Korea", "Japan"] | None = Field(
        default=None,
        description="Optional filter to show packages only from a specific country (China, Korea, or Japan). "
        "If None, shows packages from all countries.",
    )
    language: Literal["en", "uk", "ru", "uz"] = Field(
        default="uk", description="What language is used user while request."
    )


class GetPackageListServices(AbstractTool):
    name = "get_packages_list"

    # Used statuses for check
    STATUSES_MAPPING: ClassVar[dict[str, list[int]]] = {
        "In Warehouse": [
            5,  # Очікує відправки
            7,  # Комплектація
            23,
            # Доставка призупинена (посилки, які на складі, але не відправились, бо треба підтвердження від користувача по об'ємній вазі)
        ],
        "In Ukraine": [
            13,  # Прийнято підрозділом доставки
            22,  # Прийнято ММПО
            27,  # Митне оформлення
        ],
        "Arrived at the delivery department": [
            13,  # Прийнято підрозділом доставки
        ],
        "On Customs": [
            27,  # Митне оформлення
        ],
        "In Transit": [
            6,  # Відправлений
            22,  # Прийнято ММПО
            23,  # Доставка призупинена (посилки, які прибули в Україну, але не були оплачені)
            27,  # Митне оформлення
            34,  # Утилізація
            24,  # Доставка відновлена (посилки, які прибули в Україну і були оплачені після цього)
        ],
    }

    @monitor_async_performance
    @catch_tool_errors
    async def run_tool(self, args: GetPackageListInput) -> str:

        logger.info("Fetching packages list")

        items = packages.list_for(DEMO_USER_SUB, args.limit)

        if not items:
            return "📭 Активних посилок не знайдено."

        status_ids_to_check = (
            self.STATUSES_MAPPING.get(args.package_status_filter, [])
            if args.package_status_filter
            else None
        )

        shipments: dict[str, list[str]] = {}
        for shipment in items:
            track_number = shipment.get("trackNumber")
            status = shipment.get("status", {})
            shipment_status_id = status.get("id")
            shipment_status = (
                status.get("name", "Невідомо")
                if shipment_status_id != 13
                else "Очікує у відділенні"
            )
            warehouse = shipment.get("packages", [{}])[0].get("warehouse", {})
            warehouse_country = warehouse.get("country", {}).get("name")

            # Filter by status if specified
            if status_ids_to_check and shipment_status_id not in status_ids_to_check:
                continue

            # Skip shipments with status 23 (Delivery suspended) based on context:
            # - In Warehouse: exclude if already sent (has sendingDate)
            # - In Transit: exclude if not yet sent (no sendingDate)
            sending_date = shipment.get("sendingDate")
            if shipment_status_id == 23 and (
                (args.package_status_filter == "In Warehouse" and sending_date)
                or (args.package_status_filter == "In Transit" and not sending_date)
            ):
                continue

            # Skip shipments with status 24 (Delivery resumed) or 34 (Disposal) in Transit if not yet sent
            if (
                args.package_status_filter == "In Transit"
                and shipment_status_id in [24, 34]
                and not sending_date
            ):
                continue

            if args.country_name and warehouse_country != args.country_name:
                continue

            country = COUNTRY_UK.get(warehouse_country, warehouse_country or "Невідомо")

            shipment_info = f"{track_number} (Статус: {shipment_status})"

            if country not in shipments:
                shipments[country] = []

            shipments[country].append(shipment_info)

        shipments_amount = sum(len(s_list) for s_list in shipments.values())

        localized_status = (
            STATUS_UK[args.package_status_filter]
            if args.package_status_filter
            else None
        )

        if shipments_amount == 0:
            if args.country_name or (args.country_name and args.package_status_filter):
                return f"📭 Активних посилок з країни {args.country_name} не знайдено."
            elif args.package_status_filter:
                return (
                    f"📭 Активних посилок зі статусом '{localized_status}' не знайдено."
                )
            else:
                return "📭 Активних посилок не знайдено."

        if args.country_name or (args.country_name and args.package_status_filter):
            result = (
                f"📦 Ваші {shipments_amount} активні посилки з {args.country_name}:\n\n"
            )
        elif args.package_status_filter:
            result = f"📦 Ваші {shipments_amount} активні посилки зі статусом '{localized_status}':\n\n"
        else:
            result = f"📦 Ваші {shipments_amount} активні посилки:\n\n"

        for i, (country, shipment_list) in enumerate(shipments.items(), 1):
            result += f"{i}. 🌍 {country}:\n"
            result += "\n".join(f"   - {s}" for s in shipment_list) + "\n"

        if args.package_status_filter == "In Warehouse":
            result += "\n\n💡 Якщо хочете я також можу перевірити чи є у вас товари на складі."

        logger.info(f"Found {shipments_amount} active shipments")
        return result
