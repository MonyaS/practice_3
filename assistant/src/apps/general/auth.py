from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import config
from apps.general.errors import AuthError

bearer = HTTPBearer(auto_error=False)


def unauthorized(status: int = 401) -> JSONResponse:
    return JSONResponse(
        {"message": "Unauthorized", "data": None, "error": "Unauthorized"},
        status_code=status,
    )


def token_required(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    """Require `Authorization: Bearer <AUTHORIZATION_TOKEN>`. An empty configured token rejects everything."""
    expected = config.AUTHORIZATION_TOKEN
    token = credentials.credentials.strip() if credentials else ""
    if not token or not expected:
        raise AuthError(unauthorized())
    if not hmac.compare_digest(token.encode(), expected.encode()):
        raise AuthError(unauthorized())
