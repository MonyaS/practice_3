from __future__ import annotations

import logging
import re
import time

from fastapi import APIRouter, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from starlette.types import ASGIApp, Message, Receive, Scope, Send

import config

log = logging.getLogger(__name__)

REQUEST_SECONDS = Histogram(
    "http_request_duration_seconds",
    "Request latency",
    ["method", "route"],
    buckets=(0.01, 0.05, 0.1, 0.5, 1, 2, 5, 10, 30, 60, 120),
)
REQUESTS = Counter(
    "http_requests_total", "Requests by status", ["method", "route", "status"]
)
LIMIT_BLOCKS = Counter(
    "limit_blocks_total", "429 answers", ["reason"]
)  # rate_limit | daily_budget
CACHE_REQUESTS = Counter("cache_requests_total", "Chat cache lookups", ["result"])
GUARDRAIL_BLOCKS = Counter("guardrail_blocks_total", "Guardrail hits", ["kind"])
PRICE_MISSING = Counter(
    "budget_price_missing_total",
    "Model calls that could not be priced (model absent from MODEL_PRICES)",
    ["model"],
)
ANSWERS = Counter("answers_total", "Finished runs that produced an answer")
DONT_KNOW = Counter("dont_know_answers_total", "Answers that admit not knowing")
BUDGET_USED = Gauge(
    "budget_used_ratio", "Share of today's budget spent", ["assistant_id"]
)
JOBS_IN_FLIGHT = Gauge("jobs_in_flight", "Background jobs pending or running")

DONT_KNOW_RE = re.compile(
    r"не знаю|не маю (?:точної )?(?:інформації|даних)|не вдалося знайти|не можу знайти"
    r"|i don'?t know|i do not know|no information|couldn'?t find",
    re.IGNORECASE,
)

metrics_router = APIRouter()


@metrics_router.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def observe_answer(text: str) -> None:
    ANSWERS.inc()
    if DONT_KNOW_RE.search(text):
        DONT_KNOW.inc()


def check_budget_alert(ratio: float | None, assistant_id: str = "") -> str | None:
    """Message when today's spend reached ALERT_BUDGET_RATIO (80% by default), else None."""
    if ratio is None or ratio < config.ALERT_BUDGET_RATIO:
        return None
    return (
        f"budget_alert: assistant {assistant_id or '?'} spent {ratio:.0%} of its daily budget; "
        "notify the service owner and raise daily_budget_usd or expect 429 daily_budget_exceeded"
    )


def observe_budget(assistant_id: str, ratio: float | None) -> None:
    if ratio is None:
        return
    BUDGET_USED.labels(assistant_id).set(ratio)
    if alert := check_budget_alert(ratio, assistant_id):
        log.warning(
            alert,
            extra={
                "event": "budget_alert",
                "assistant_id": assistant_id,
                "ratio": ratio,
            },
        )


class MetricsMiddleware:
    """Pure ASGI (not BaseHTTPMiddleware: it would buffer SSE). Latency and status per route template."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        status = {"code": 500}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            if route != "/metrics":
                REQUEST_SECONDS.labels(scope["method"], route).observe(
                    time.perf_counter() - started
                )
                REQUESTS.labels(scope["method"], route, str(status["code"])).inc()
