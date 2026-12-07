from __future__ import annotations

import json
from functools import wraps

from flask import request
from marshmallow import Schema, ValidationError


def invalid(details) -> tuple[dict, int]:
    return {"error": "Validation error", "details": details}, 422


def merge_metadata(
    client: dict | None, stored: dict | None, reserved: tuple[str, ...]
) -> dict:
    """Client-supplied metadata without the reserved (internal) keys, plus the stored values of those keys.

    Reserved keys carry internal state (pending required_action, message type...): a client must be able
    neither to set them nor to erase them.
    """
    merged = {k: v for k, v in (client or {}).items() if k not in reserved}
    for key in reserved:
        if stored and key in stored:
            merged[key] = stored[key]
    return merged


def body(schema_cls: type[Schema]):
    """Load the JSON body through `schema_cls` and pass it as the first argument. Empty body = {}."""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            raw = request.get_data()
            try:
                payload = json.loads(raw) if raw.strip() else {}
            except ValueError:
                return invalid({"_body": ["Invalid JSON"]})
            try:
                data = schema_cls().load(payload)
            except ValidationError as e:
                return invalid(e.messages)
            return func(data, *args, **kwargs)

        return wrapper

    return decorator


def arguments(schema_cls: type[Schema]):
    """Same as `body`, for the query string."""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                data = schema_cls().load(request.args.to_dict())
            except ValidationError as e:
                return invalid(e.messages)
            return func(data, *args, **kwargs)

        return wrapper

    return decorator
