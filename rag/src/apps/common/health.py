from __future__ import annotations

import hmac
import os

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text

from apps.common.logger import get_logger
from sql_services.db import engine

log = get_logger()

health_router = APIRouter(tags=["Service"])


@health_router.get("/health")
def health(token: str = Query(default="")) -> dict[str, str]:
    """Token-protected status: `{"db": "pass" | "fail"}` (`SELECT 1` through the app's engine)."""
    expected = os.getenv("HEALTH_TOKEN", "")
    if not expected or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as e:
        log.error(f"Health check: database is unreachable: {e}")
        return {"db": "fail"}
    return {"db": "pass"}
