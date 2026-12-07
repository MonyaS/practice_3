from __future__ import annotations

import hmac
import os

from fastapi import Header, HTTPException


def token_required(authorization: str | None = Header(default=None)) -> None:
    """`Depends` guard: `Authorization: Bearer <AUTHORIZATION_TOKEN>`, else 401."""
    expected = os.getenv("AUTHORIZATION_TOKEN", "")
    scheme, _, token = (authorization or "").partition(" ")
    if not expected or scheme.lower() != "bearer" or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")
