"""Prometheus metrics helpers for deploy workers."""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Iterator, Optional, Tuple

import psutil
from prometheus_client import Counter, Gauge, Histogram

# Prometheus metric objects
DEPLOY_WORKER_RUNS_TOTAL = Counter(
    "deploy_worker_runs_total",
    "Total number of deployment worker executions started.",
)

DEPLOY_WORKER_COMPLETED_TOTAL = Counter(
    "deploy_worker_completed_total",
    "Total number of deployment worker executions completed grouped by status.",
    ["status"],
)

DEPLOY_WORKER_ACTIVE = Gauge(
    "deploy_worker_active",
    "Number of deployment worker tasks currently running.",
)

DEPLOY_WORKER_LAST_CPU_PERCENT = Gauge(
    "deploy_worker_last_cpu_percent",
    "CPU percent for the deploy API process measured at the end of the last deployment worker run.",
)

DEPLOY_WORKER_LAST_MEMORY_MEGABYTES = Gauge(
    "deploy_worker_last_memory_megabytes",
    "Resident memory size (MiB) for the deploy API process measured at the end of the last deployment worker run.",
)

DEPLOY_WORKER_DURATION_SECONDS = Histogram(
    "deploy_worker_duration_seconds",
    "Histogram of deployment worker execution durations in seconds.",
    buckets=(0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600, float("inf")),
)

_process = psutil.Process()
# Prime cpu_percent to avoid returning 0.0 on the first call
_process.cpu_percent(interval=None)


def _sample_process_resources() -> Tuple[float, float]:
    """Return tuple of (cpu_percent, rss_megabytes) for the current process."""
    cpu_percent = _process.cpu_percent(interval=0.1)
    memory_megabytes = float(_process.memory_info().rss) / (1024 * 1024)
    return cpu_percent, memory_megabytes


@contextmanager
def track_deploy_worker(status_on_error: str = "failed") -> Iterator[None]:
    """Context manager to simplify metric bookkeeping around deploy workers."""
    DEPLOY_WORKER_RUNS_TOTAL.inc()
    DEPLOY_WORKER_ACTIVE.inc()
    start_time = time.monotonic()
    status: Optional[str] = None

    try:
        yield
        status = "success"
    except Exception:
        status = status_on_error
        raise
    finally:
        duration = time.monotonic() - start_time
        DEPLOY_WORKER_DURATION_SECONDS.observe(duration)

        try:
            cpu_percent, memory_megabytes = _sample_process_resources()
        except Exception:
            cpu_percent = None
            memory_megabytes = None

        if status is None:
            status = status_on_error

        DEPLOY_WORKER_COMPLETED_TOTAL.labels(status=status).inc()
        DEPLOY_WORKER_ACTIVE.dec()

        if cpu_percent is not None:
            DEPLOY_WORKER_LAST_CPU_PERCENT.set(cpu_percent)
        if memory_megabytes is not None:
            DEPLOY_WORKER_LAST_MEMORY_MEGABYTES.set(memory_megabytes)


__all__ = [
    "DEPLOY_WORKER_RUNS_TOTAL",
    "DEPLOY_WORKER_COMPLETED_TOTAL",
    "DEPLOY_WORKER_ACTIVE",
    "DEPLOY_WORKER_LAST_CPU_PERCENT",
    "DEPLOY_WORKER_LAST_MEMORY_MEGABYTES",
    "DEPLOY_WORKER_DURATION_SECONDS",
    "track_deploy_worker",
]
