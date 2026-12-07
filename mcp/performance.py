"""Performance monitoring and metrics collection."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import wraps
from typing import Any

import psutil

from logger import logger


@dataclass
class PerformanceMetrics:
    """Performance metrics data structure."""

    function_name: str
    call_count: int = 0
    total_time: float = 0.0
    min_time: float = float("inf")
    max_time: float = 0.0
    error_count: int = 0
    last_called: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def average_time(self) -> float:
        """Calculate average execution time."""
        return self.total_time / self.call_count if self.call_count > 0 else 0.0


class PerformanceMonitor:
    """Performance monitoring and metrics collection."""

    def __init__(self) -> None:
        self.metrics: dict[str, PerformanceMetrics] = {}
        self._lock = threading.Lock()
        self.start_time = datetime.now(UTC)

    def record_execution(
        self, function_name: str, execution_time: float, success: bool = True
    ) -> None:
        """Record function execution metrics."""
        with self._lock:
            if function_name not in self.metrics:
                self.metrics[function_name] = PerformanceMetrics(function_name)

            metric = self.metrics[function_name]
            metric.call_count += 1
            metric.total_time += execution_time
            metric.min_time = min(metric.min_time, execution_time)
            metric.max_time = max(metric.max_time, execution_time)
            metric.last_called = datetime.now(UTC)

            if not success:
                metric.error_count += 1

    def get_metrics(self, function_name: str | None = None) -> dict[str, Any]:
        """Get performance metrics."""
        with self._lock:
            if function_name:
                if function_name in self.metrics:
                    metric = self.metrics[function_name]
                    return {
                        "function_name": metric.function_name,
                        "call_count": metric.call_count,
                        "total_time": round(metric.total_time, 3),
                        "average_time": round(metric.average_time, 3),
                        "min_time": round(metric.min_time, 3),
                        "max_time": round(metric.max_time, 3),
                        "error_count": metric.error_count,
                        "error_rate": (
                            round(metric.error_count / metric.call_count * 100, 2)
                            if metric.call_count > 0
                            else 0
                        ),
                        "last_called": metric.last_called.isoformat(),
                    }
                return {}

            return {
                name: {
                    "function_name": metric.function_name,
                    "call_count": metric.call_count,
                    "total_time": round(metric.total_time, 3),
                    "average_time": round(metric.average_time, 3),
                    "min_time": round(metric.min_time, 3),
                    "max_time": round(metric.max_time, 3),
                    "error_count": metric.error_count,
                    "error_rate": (
                        round(metric.error_count / metric.call_count * 100, 2)
                        if metric.call_count > 0
                        else 0
                    ),
                    "last_called": metric.last_called.isoformat(),
                }
                for name, metric in self.metrics.items()
            }

    def get_system_metrics(self) -> dict[str, Any]:
        """Get system performance metrics."""
        try:
            memory = psutil.virtual_memory()
            cpu_percent = psutil.cpu_percent(interval=1)
            disk = psutil.disk_usage("/")

            uptime = datetime.now(UTC) - self.start_time

            return {
                "uptime_seconds": int(uptime.total_seconds()),
                "uptime_formatted": str(uptime),
                "memory": {
                    "total": memory.total,
                    "available": memory.available,
                    "used": memory.used,
                    "percentage": memory.percent,
                },
                "cpu_percentage": cpu_percent,
                "disk": {
                    "total": disk.total,
                    "used": disk.used,
                    "free": disk.free,
                    "percentage": (disk.used / disk.total) * 100,
                },
            }
        except Exception as e:  # noqa: BLE001 - metrics must never break the endpoint
            logger.error(f"Error getting system metrics: {e}")
            return {"error": str(e)}

    def get_summary(self) -> dict[str, Any]:
        """Get performance summary."""
        with self._lock:
            total_calls = sum(metric.call_count for metric in self.metrics.values())
            total_errors = sum(metric.error_count for metric in self.metrics.values())
            total_time = sum(metric.total_time for metric in self.metrics.values())

            most_called = max(
                self.metrics.values(), key=lambda m: m.call_count, default=None
            )
            slowest = max(
                self.metrics.values(), key=lambda m: m.average_time, default=None
            )

            return {
                "total_function_calls": total_calls,
                "total_errors": total_errors,
                "overall_error_rate": (
                    round(total_errors / total_calls * 100, 2) if total_calls > 0 else 0
                ),
                "total_execution_time": round(total_time, 3),
                "most_called_function": (
                    most_called.function_name if most_called else None
                ),
                "slowest_function": slowest.function_name if slowest else None,
                "functions_monitored": len(self.metrics),
            }

    def reset_metrics(self) -> None:
        """Reset all performance metrics."""
        with self._lock:
            self.metrics.clear()
            self.start_time = datetime.now(UTC)
        logger.info("Performance metrics reset")


# Global performance monitor instance
performance_monitor = PerformanceMonitor()


def monitor_async_performance(func: Callable) -> Callable:
    """Decorator to monitor async function performance.

    On a class-based tool the method is always `run_tool`, so metrics fall back
    to `self.name` — otherwise every such tool shares one bucket.
    """

    @wraps(func)
    async def wrapper(*args, **kwargs):
        start_time = time.time()
        success = True

        try:
            result = await func(*args, **kwargs)
            return result
        except Exception:
            success = False
            raise
        finally:
            execution_time = time.time() - start_time
            tool_name = getattr(args[0], "name", None) if args else None
            performance_monitor.record_execution(
                tool_name if isinstance(tool_name, str) else func.__name__,
                execution_time,
                success,
            )

    return wrapper
