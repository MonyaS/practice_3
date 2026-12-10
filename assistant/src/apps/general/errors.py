from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

log = logging.getLogger(__name__)


def to_response(
    result: tuple[dict | list, int], headers: dict[str, str] | None = None
) -> JSONResponse:
    """`(body, status)` - what `LLMAgent.invoke()/resume()` and the business layer return - as a JSON response."""
    body, status = result
    return JSONResponse(body, status_code=status, headers=headers)


def error_response(
    message: str, status: int, headers: dict[str, str] | None = None
) -> JSONResponse:
    return to_response(({"error": message}, status), headers)


class AuthError(Exception):
    """Carries the ready 401 response: the Bearer (JSON) and the admin Basic (plain text) flavours differ."""

    def __init__(self, response: Response) -> None:
        super().__init__("Unauthorized")
        self.response = response


def validation_details(exc: RequestValidationError) -> dict[str, list[str]]:
    """`{field: [messages]}` - the shape the API has always answered with in `details`."""
    details: dict[str, list[str]] = {}
    for err in exc.errors():
        loc = err["loc"][1:]  # drop "body" / "query" / "path"
        if err["type"] == "json_invalid":
            field, message = "_body", "Invalid JSON"
        else:
            field, message = ".".join(str(p) for p in loc) or "_body", err["msg"]
        details.setdefault(field, []).append(message)
    return details


def register_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def on_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return to_response(
            ({"error": "Validation error", "details": validation_details(exc)}, 422)
        )

    @app.exception_handler(AuthError)
    async def on_auth_error(request: Request, exc: AuthError) -> Response:
        return exc.response

    @app.exception_handler(Exception)
    async def on_unhandled_error(request: Request, exc: Exception) -> JSONResponse:
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return error_response(str(exc), 500)
