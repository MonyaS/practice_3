from __future__ import annotations

import time

from sqlalchemy.exc import IntegrityError

from sql_services.models import Session, SideEffectLogModel


def get_side_effect(idempotency_key: str) -> SideEffectLogModel | None:
    with Session() as session:
        return (
            session.query(SideEffectLogModel)
            .filter_by(idempotency_key=idempotency_key)
            .first()
        )


def add_side_effect(
    idempotency_key: str, thread_id: str | None, tool_name: str, args: dict, result: str
) -> bool:
    """Record an executed side-effect action. False if the key already exists (lost a race)."""
    with Session() as session:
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
            session.commit()
            return True
        except IntegrityError:
            session.rollback()
            return False
        except Exception:
            session.rollback()
            raise
