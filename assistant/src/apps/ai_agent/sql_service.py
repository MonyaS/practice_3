from __future__ import annotations

import time

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from sql_services.models import Session, SideEffectLogModel


async def get_side_effect(idempotency_key: str) -> SideEffectLogModel | None:
    async with Session() as session:
        return await session.scalar(
            select(SideEffectLogModel).where(
                SideEffectLogModel.idempotency_key == idempotency_key
            )
        )


async def delete_side_effect(idempotency_key: str) -> bool:
    """Admin-only: drops the idempotency guard for one key, so the matching action can run again."""
    async with Session() as session:
        try:
            row = await session.scalar(
                select(SideEffectLogModel).where(
                    SideEffectLogModel.idempotency_key == idempotency_key
                )
            )
            if not row:
                return False
            await session.delete(row)
            await session.commit()
            return True
        except Exception:
            await session.rollback()
            raise


async def add_side_effect(
    idempotency_key: str, thread_id: str | None, tool_name: str, args: dict, result: str
) -> bool:
    """Record an executed side-effect action. False if the key already exists (lost a race)."""
    async with Session() as session:
        try:
            session.add(
                SideEffectLogModel(
                    idempotency_key=idempotency_key,
                    thread_id=thread_id,
                    tool_name=tool_name,
                    args=args,
                    result=result,
                    created_at=int(time.time()),
                )
            )
            await session.commit()
            return True
        except IntegrityError:
            await session.rollback()
            return False
        except Exception:
            await session.rollback()
            raise
