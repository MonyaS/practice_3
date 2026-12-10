from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends
from fastapi.responses import Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials

import config
from apps.general.errors import AuthError

basic = HTTPBasic(auto_error=False)


def basic_auth_required(
    creds: Annotated[HTTPBasicCredentials | None, Depends(basic)],
) -> None:
    """Browser-friendly counterpart of `apps.general.auth.token_required`: the API uses a Bearer
    header, but a browser navigating to an HTML page can't send one, so the admin UI reuses the
    same AUTHORIZATION_TOKEN as an HTTP Basic password instead (any username)."""
    expected = config.AUTHORIZATION_TOKEN
    if (
        not expected
        or not creds
        or not hmac.compare_digest(creds.password.encode(), expected.encode())
    ):
        raise AuthError(
            Response(
                "Unauthorized",
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="assistant admin"'},
            )
        )
