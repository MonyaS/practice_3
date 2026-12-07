from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from logger import logger
from mocks import orders
from performance import monitor_async_performance
from tools.abstract_tool import AbstractTool, catch_tool_errors

NOT_FOUND = (
    "🔎 За номером **{track_number}** нічого не знайдено.\n\n"
    "Будь ласка, перевірте правильність номера.\n"
    "• Якщо це номер **посилки**, він має відображатися в розділі відстеження.\n"
    "• Якщо це номер **замовлення на склад/товар**, перевірте статус у відповідному розділі.\n"
    "• Якщо це номер **замовлення на викуп** (ORD-..., PC-...), перевірте його в розділі викупу.\n"
    "Зверніть увагу, трек-номер по Китаю Вам обов’язково необхідно зареєструвати в особистому кабінеті, щоб товар могли прийняти до Вашого кабінету."
)


class GetOrderInformationInput(BaseModel):
    language: Literal["en", "uk", "ru", "uz"] = Field(
        default="uk", description="What language is used user while request."
    )

    track_number: str = Field(
        description="The ACTUAL tracking number provided by the user. "
        "NEVER use placeholder values. NEVER invent tracking numbers. "
        "If user didn't provide a tracking number, DO NOT call this tool - ask user for it first. "
        "Supported formats: MGRMY..., MGCMY..., ORD-..., PC-..., numeric product IDs."
    )


def format_packages_in_shipment(packages_info: list[dict[str, Any]]) -> str:
    """Format the product track numbers inside a parcel."""
    if not packages_info:
        return "📭 Немає інформації про пакунки в посилці."

    formatted_packages = []
    for package in packages_info:
        category = (
            package.get("products", [{}])[0].get("category", {}).get("name", "Невідомо")
        )
        formatted_packages.append(
            f"• 🏷️ Трек-номер товару: {package.get('trackNumber')} (Категорія: {category})"
        )

    return "\n".join(formatted_packages)


def format_shipment(shipment_info: dict[str, Any]) -> str:
    shipment_track_number = shipment_info.get("trackNumber", "")
    shipment_cab_status = shipment_info.get("status", {}).get("name", "Невідомо")
    address = shipment_info.get("address", {})
    shipment_recipient = address.get("recipientReprName", "Невідомо")
    shipment_address = address.get("recipientReprAddress", "Невідомо")

    packages = shipment_info.get("packages", [])
    expected_date = shipment_info.get("expectedDate") or "Не вказано"
    delivery_price = shipment_info.get("deliveryPrice", "Невідомо")
    currency = (
        packages[0].get("warehouse", {}).get("currency", {}).get("name", "")
        if packages
        else ""
    )
    calculated_parcel_weight = shipment_info.get("calculatedWeight", 0.0)
    is_paid = "✅ Так" if shipment_info.get("isPaid") else "❌ Ні"
    delivery_path = shipment_info.get("deliveryPath", {}).get("name", "Невідомо")

    result = f"📦 **Посилка {shipment_track_number}**\n\n"
    result += f"🛍️ **Товари в посилці:**\n{format_packages_in_shipment(packages)}\n\n"

    result += "📋 Деталі посилки:\n"
    result += f"🔄 **Статус:** {shipment_cab_status}\n"

    if not shipment_track_number.startswith("MC"):
        result += f"💵 **Вартість доставки:** {delivery_price} {currency}\n"
        result += f"🚚 **Тип доставки:** {delivery_path}\n"
        result += f"⚖️ **Розрахункова вага посилки:** {calculated_parcel_weight} кг\n"
        result += f"💳 **Оплачено:** {is_paid}\n"
        result += f"👤 **Одержувач:** {shipment_recipient}\n"
        result += f"📍 **Адреса доставки:** {shipment_address}\n"
        result += f"📅 **Орієнтовна/очікувана дата прибуття (до ММПО Львів):** {expected_date}\n"
    else:
        result += "⏳ Ваша посилка наразі знаходиться на комплектації. Термін комплектації посилки триває від 1 до 4 днів. Після завершення комплектації вам буде присвоєно міжнародний трек-номер, і вам буде виставлено рахунок на оплату."

    tracking = shipment_info.get("tracking")
    if tracking:
        latest_status = tracking[-1]
        last_update = (latest_status.get("eventDateTime") or "Не вказано")[:10]
        event_code = latest_status.get("eventCode")
        status = (
            latest_status.get("eventDescrDescrUA", "Статус не вказано")
            if event_code != 1214
            else "Очікує у відділенні"
        )
        country = latest_status.get("eventCountryDescr", {}).get("descrUA", "")
        if country:
            country = country.capitalize()
        city = latest_status.get("eventCityDescr", {}).get("descrUA", "")
        details = latest_status.get("eventDetailDescr", {}).get("descrUA", "")

        result += "\n🕒 **Останнє оновлення:**\n"
        result += f"📅 Дата: {last_update}\n"
        result += f"🔄 Статус в трекінгу: {status}\n"

        if country:
            result += f"🌍 Країна: {country}\n"
        if city:
            result += f"🏙️ Місто: {city}\n"
        if details:
            result += f"📝 Деталі: {details}\n"
        if (
            event_code
            in [
                808,  # Відправка з міжнародного сортувального центру у напрямку міста доставки
                505,  # Надходження до міжнародного сортувального центру
            ]
        ):
            result += "ℹ️ Після прибуття у Львів, орієнтовно, протягом 1-3 днів посилка передається локальним службам доставки."

        if (
            event_code == 1315
        ):  # Відправлення видане кур’єру і прямує у підрозділ отримання
            result += "🚗 Посилка вже передана кур'єру і прямує до вас. Для того, щоб дізнатись орієнтовний термін доставки, то вам потрібно уточнювати інформацію в локального перевізника, який буде здійснювати доставку у вашому місті."
    else:
        result += "\nℹ️ Детальна інформація про відстеження недоступна, або посилка ще не була відправлена зі складу."

    return result


def format_product_order(order: dict[str, Any]) -> str:
    track_number = order.get("trackNumber")
    description = order.get("description", "Немає опису")
    category = (
        order.get("products", [{}])[0].get("category", {}).get("name", "Невідомо")
    )
    total_price = order.get("totalPrice", "Невідомо")
    weight = order.get("weight") if order.get("weight") is not None else 0.0
    volume_weight = (
        order.get("volumeWeight") if order.get("volumeWeight") is not None else 0.0
    )
    brand = order.get("hasBrand", False)
    date_updated_status = order.get("dateUpdatedStatus", "Невідомо")
    status = order.get("status", {}).get("name", "Невідомо")
    status_description = order.get("status", {}).get("description", "")
    currency = order.get("warehouse", {}).get("currency", {}).get("name", "")

    package_status = f"""🛍️ **Статус товару {track_number}:**

📝 **Опис:** {description}
🏷️ **Категорія:** {category}
🔄 **Статус:** {status if not status_description else f"{status} ({status_description})"}
💵 **Загальна вартість:** {total_price} {currency}
⚖️ **Вага товару:** {weight} кг
📦 **Об'ємна вага товару:** {volume_weight} кг
™️ **Бренд:** {"Так" if brand else "Ні"}
🕒 **Останнє оновлення статусу:** {date_updated_status}
*Тип: Товар*"""

    # Add hint for LLM if weight is 0 (not yet at warehouse)
    if weight == 0.0:
        package_status += """
[NEXT_ACTION_REQUIRED: DO NOT call get_order_information again!
Weight=0 here means item not at warehouse yet, ask user to provide approximate weight of order if they need a weight calculation.
 PRODUCT ORDER STATUS «ОЧІКУЄТЬСЯ»:
- Apply this rule ONLY to a product order, NOT to a parcel/shipment.
- If the product has remained in status «Очікується» for more than 7 days:
    1. Explain that delivery within China may take up to 7 days.
    2. Recommend contacting the seller to verify the current order status and confirm whether the tracking number has changed.
    3. Explain that sometimes a product may arrive at the warehouse under a different tracking number.
    4. If the seller confirms that the tracking number has NOT changed, recommend asking the seller for proof that the product was delivered to the warehouse, for example a waybill/document with the warehouse stamp.
- Do NOT refer to yourself as an operator when giving this recommendation.]"""

    return package_status


def format_buyout(buyout: dict[str, Any]) -> str:
    number = buyout.get("number", "Невідомо")
    description = buyout.get("description", "Немає опису")
    request_date = buyout.get("requestDate", "Невідомо")
    value = buyout.get("value", "Невідомо")
    status = buyout.get("status", "Невідомо")
    status_text = buyout.get("statusDisplayName", "Невідомо")
    date_updated_status = buyout.get("dateUpdatedStatus", "Невідомо")
    warehouse_currency = buyout.get("warehouse", {}).get("currency", {}).get("name", "")

    result = f"""🛒 **Замовлення на викуп {number}:**

        🔄 **Статус:** {status_text}
        📅 **Дата замовлення:** {request_date}
        🕒 **Останнє оновлення статусу:** {date_updated_status}
        💵 **Загальна вартість:** {value} {warehouse_currency}
        """

    if description:
        result += f"\n📝 **Опис:** {description}"

    items = buyout.get("items", [])
    if items:
        result += f"\n\n🛍️ **Товари ({len(items)}):**\n"

        for idx, item in enumerate(items, 1):
            category_name = item.get("category", {}).get("name", "Не вказано")

            result += f"\n{idx}. 📦 **{item.get('description', 'Без опису')}**\n"
            result += f"   - 🏷️ Категорія: {category_name}\n"
            result += f"   - 🔄 Статус: {item.get('statusDisplayName', 'Невідомо')}\n"
            result += f"   - 🔢 Кількість: {item.get('qty', 0)}\n"
            result += f"   - 🔖 Трек-номер замовлення в кабінеті: {item.get('trackNumber', 'В очікуванні')}\n"

    if isinstance(status, int) and status == 1:  # Waiting for confirmation
        result += "   - ⏳ **Очікує підтвердження викупу**: Якщо замовлення очікує підтвердження цінності, це означає, що на момент викупу товару продавець вказав іншу ціну на сторінці товару. Якщо ви не погоджуєте нову ціну або у вас є домовленість з продавцем, можна скасувати замовлення, кошти повернуться вам на баланс викупу, після цього створити нове замовлення та у коментарі до викупника вказати скріншот про домовленість з продавцем щодо нижчої вартості.\n"

    return result


FORMATTERS = {
    "shipment": format_shipment,
    "product_order": format_product_order,
    "buyout": format_buyout,
}


class GetOrderInformationServices(AbstractTool):
    name = "get_order_information"

    @monitor_async_performance
    @catch_tool_errors
    async def run_tool(self, args: GetOrderInformationInput) -> str:
        logger.info(f"Looking up order {args.track_number}")
        found = orders.find(args.track_number)
        if not found:
            return NOT_FOUND.format(track_number=args.track_number)
        return FORMATTERS[found["type"]](found["data"])
