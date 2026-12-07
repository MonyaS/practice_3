from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from logger import logger
from mocks import DEMO_USER_SUB, balances
from performance import monitor_async_performance
from tools.abstract_tool import AbstractTool, catch_tool_errors


class GetUserBalanceInput(BaseModel):
    language: Literal["en", "uk", "ru", "uz"] = Field(
        default="uk", description="What language is used user while request."
    )


class GetUserBalanceServices(AbstractTool):
    name = "get_user_balance"

    @monitor_async_performance
    @catch_tool_errors
    async def run_tool(self, args: GetUserBalanceInput) -> str:
        logger.info("Fetching user balance")
        response = balances.get(DEMO_USER_SUB)
        if not response:
            return "❌ Інформація про баланс недоступна."

        result = "💰 **Ваш баланс:**\n\n"

        for balance_info in response:
            currency_code: int | None = balance_info.get("currency")
            currency = balances.CURRENCY_NAMES.get(
                currency_code or 0, str(currency_code)
            )
            value = balance_info.get("value", 0)
            debt = balance_info.get("debt", 0)
            stat_info = balance_info.get("stat_info", "")

            result += f"💵 **Баланс:** {value} {currency}\n"

            if debt < 0:
                result += f"⚠️ **Заборгованість:** {debt} {currency}\n. Схоже, що у вас є неоплачені посилки."
            else:
                result += "✅ **Заборгованість:** відсутня\n"

            if stat_info:
                result += f"📊 **Статистика:** {stat_info}\n"

            result += "\n"

        logger.info("Successfully retrieved user balance")
        return result.strip()
