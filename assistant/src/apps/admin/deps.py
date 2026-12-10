from __future__ import annotations

from fastapi import Request
from starlette.datastructures import FormData


async def form_data(request: Request) -> FormData:
    """Parsed HTML form body (admin POST handlers stay sync and run in the threadpool)."""
    return await request.form()
