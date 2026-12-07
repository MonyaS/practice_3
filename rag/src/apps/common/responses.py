from __future__ import annotations

from fastapi.responses import JSONResponse

from apps.common.logger import get_logger

log = get_logger()


def error(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": message})


def internal_error(exc: Exception, context: str = "") -> JSONResponse:
    """Log the exception with traceback and return a generic 500 without leaking internals."""
    log.exception(f"Unhandled error{': ' + context if context else ''}: {exc}")
    return error(500, "Internal server error.")
