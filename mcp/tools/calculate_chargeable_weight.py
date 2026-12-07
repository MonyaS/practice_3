from pydantic import BaseModel, Field

from logger import logger
from performance import monitor_async_performance
from tools.abstract_tool import AbstractTool, catch_tool_errors


class CalculateChargeableWeightInput(BaseModel):
    width: float = Field(description="Shipment width in meters.", gt=0)
    height: float = Field(description="Shipment height in meters.", gt=0)
    depth: float = Field(description="Shipment depth (length) in meters.", gt=0)
    actual_weight: float = Field(
        description="Actual shipment weight in kilograms.", gt=0
    )


class CalculateChargeableWeightServices(AbstractTool):
    name = "calculate_chargeable_weight"

    @monitor_async_performance
    @catch_tool_errors
    async def run_tool(self, args: CalculateChargeableWeightInput) -> str:
        logger.info(
            f"Calculating chargeable weight: "
            f"width={args.width}, height={args.height}, depth={args.depth}, actual_weight={args.actual_weight}"
        )

        volume = args.width * args.height * args.depth
        volume_weight = volume * 167

        threshold = args.actual_weight * 2.2

        if volume_weight > threshold:
            chargeable_weight = (
                (volume_weight - args.actual_weight) / 2.2
            ) + args.actual_weight
            volume_applied = True
        else:
            chargeable_weight = args.actual_weight
            volume_applied = False

        answer = "🧮 **Розрахунок ваги посилки:**\n\n"

        answer += "📐 **Вхідні дані:**\n"
        answer += f"• ↔️ Ширина: {args.width:g} м\n"
        answer += f"• ↕️ Висота: {args.height:g} м\n"
        answer += f"• 📏 Глибина: {args.depth:g} м\n"
        answer += f"• ⚖️ Фактична вага: {args.actual_weight:.2f} кг\n\n"

        answer += "📦 **Об'ємна вага:**\n"
        answer += (
            f"{args.width:g} × {args.height:g} × {args.depth:g} × 167 = "
            f"**{volume_weight:.2f} кг**\n\n"
        )

        if volume_applied:
            answer += (
                "Об'ємна вага перевищує фактичну вагу більш ніж у **2,2 рази**.\n"
                "Для розрахунку вартості доставки застосовується розрахункова вага:\n\n"
            )
            answer += (
                f"({volume_weight:.2f} − {args.actual_weight:.2f}) / 2.2 + "
                f"{args.actual_weight:.2f} = **{chargeable_weight:.2f} кг**\n\n"
            )
        else:
            answer += (
                "Об'ємна вага не перевищує фактичну вагу більш ніж у **2,2 рази**.\n"
                "Для розрахунку вартості доставки використовується фактична вага.\n\n"
            )

        answer += f"✅ **Розрахункова вага:** {chargeable_weight:.2f} кг\n\n"

        answer += (
            "ℹ️ _Попередній розрахунок є орієнтовним. "
            "Фінальна розрахункова вага може змінитися після комплектації "
            "та фактичного вимірювання посилки._"
        )

        logger.info(
            f"Successfully calculated volume_weight={volume_weight:.2f} kg, "
            f"chargeable_weight={chargeable_weight:.2f} kg"
        )

        return answer
