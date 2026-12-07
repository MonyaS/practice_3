from __future__ import annotations

import time

from sql_services.models import Session, UserFactModel


def upsert_fact(
    user_id: str,
    key: str,
    fact: str,
    source: str,
    ttl_days: int,
    now: int | None = None,
) -> None:
    """New fact with an existing (user_id, key) replaces the old one and restarts its TTL."""
    now = int(now if now is not None else time.time())
    with Session() as session:
        try:
            row = (
                session.query(UserFactModel).filter_by(user_id=user_id, key=key).first()
            )
            if row:
                row.fact, row.source, row.created_at, row.expires_at = (
                    fact,
                    source,
                    now,
                    now + ttl_days * 86400,
                )
            else:
                session.add(
                    UserFactModel(
                        user_id=user_id,
                        key=key,
                        fact=fact,
                        source=source,
                        created_at=now,
                        expires_at=now + ttl_days * 86400,
                    )
                )
            session.commit()
        except Exception:
            session.rollback()
            raise


def get_active_facts(
    user_id: str, limit: int, now: int | None = None
) -> list[UserFactModel]:
    """Not expired facts of the user, freshest first, at most `limit`."""
    now = int(now if now is not None else time.time())
    with Session() as session:
        return (
            session.query(UserFactModel)
            .filter(UserFactModel.user_id == user_id, UserFactModel.expires_at > now)
            .order_by(UserFactModel.created_at.desc(), UserFactModel.id.desc())
            .limit(limit)
            .all()
        )
