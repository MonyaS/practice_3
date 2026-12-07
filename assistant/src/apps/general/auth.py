from __future__ import annotations

import hmac
from functools import wraps

from flask import request

import config


def unauthorized(status: int = 401):
    return {"message": "Unauthorized", "data": None, "error": "Unauthorized"}, status


def token_required(func):
    """Require `Authorization: Bearer <AUTHORIZATION_TOKEN>`. An empty configured token rejects everything."""

    @wraps(func)
    def wrapper(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        scheme, _, token = header.partition(" ")
        expected = config.AUTHORIZATION_TOKEN
        if scheme.lower() != "bearer" or not token or not expected:
            return unauthorized()
        if not hmac.compare_digest(token.strip().encode(), expected.encode()):
            return unauthorized()
        return func(*args, **kwargs)

    return wrapper
