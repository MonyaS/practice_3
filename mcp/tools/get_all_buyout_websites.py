from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from logger import logger
from mocks import buyout_websites
from performance import monitor_async_performance
from tools.abstract_tool import AbstractTool, catch_tool_errors


class GetAllBuyoutWebsitesInput(BaseModel):
    language: Literal["en", "uk", "ru", "uz"] = Field(
        default="uk", description="What language is used user while request."
    )


class GetAllBuyoutWebsitesServices(AbstractTool):
    name = "get_all_buyout_websites"

    @monitor_async_performance
    @catch_tool_errors
    async def run_tool(self, args: GetAllBuyoutWebsitesInput) -> str:
        logger.info("Fetching all available buyout websites")

        # Get all available websites
        all_websites = buyout_websites.get_all()

        if not all_websites:
            return "❌ На жаль, наразі немає доступних сайтів для викупу."

        # Group websites by country
        websites_by_country: dict[str, list[str]] = {}
        for website in all_websites:
            websites_by_country.setdefault(website["country"], []).append(
                website["name"]
            )

        # Build the answer
        answer = "🌐 Список всіх доступних сайтів для викупу:\n\n"

        for country in sorted(websites_by_country.keys()):
            answer += f"🌍 {country}:\n"
            for site in sorted(websites_by_country[country]):
                answer += f"   🛒 {site}\n"
            answer += "\n"

        answer += (
            f"📊 Загалом доступно {len(all_websites)} сайтів для викупу.\n\n"
            "Не знайшли потрібного магазину? Не спішіть засмучуватися - надішліть нам посилання на сторінку товару, а ми викупимо і доставимо його вам."
        )

        logger.info(f"Successfully retrieved {len(all_websites)} buyout websites")
        return answer
