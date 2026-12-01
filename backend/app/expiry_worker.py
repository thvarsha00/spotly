"""Background hold-expiry loop, started and stopped by the FastAPI lifespan.

LIMITATIONS
- Runs inside the API process, so it only runs while the API is running. Holds that
  expire during downtime are expired by the first sweep after start-up; until then
  their inventory stays reserved.
- A Python thread cannot be killed. On shutdown we ask the running sweep to stop
  between batches and wait for it (up to SHUTDOWN_TIMEOUT_SECONDS). Each batch is a
  single atomic transaction, so a batch is either fully committed or fully rolled back.
"""
import asyncio
import logging
import math
import threading
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from app import config
from app.db import SessionLocal
from app.hold_lifecycle import DEFAULT_BATCH_SIZE, expire_due_holds

logger = logging.getLogger("spotly.expiry")
MAX_BATCHES_PER_SWEEP = 100
SHUTDOWN_TIMEOUT_SECONDS = 15.0


def _setting(name: str, default):
    """Read a setting from app.config, whether it is a module constant or on `settings`."""
    value = getattr(config, name, None)
    if value is None:
        holder = getattr(config, "settings", None)
        if holder is not None:
            value = getattr(holder, name, None)
            if value is None:
                value = getattr(holder, name.lower(), None)
    return default if value is None else value


def _sweep_interval() -> float:
    """SWEEP_INTERVAL_SECONDS as a finite, positive float. Raises ValueError otherwise."""
    raw = _setting("SWEEP_INTERVAL_SECONDS", 10)
    if isinstance(raw, bool):
        raise ValueError("SWEEP_INTERVAL_SECONDS must be a number")
    try:
        interval = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"SWEEP_INTERVAL_SECONDS must be a number, got {raw!r}") from None
    if not math.isfinite(interval) or interval <= 0:
        raise ValueError(f"SWEEP_INTERVAL_SECONDS must be positive, got {raw!r}")
    return interval


def sweep_once(stop: threading.Event | None = None) -> int:
    """Synchronous sweep: drain due holds in bounded batches. Runs in a worker thread.

    `stop` is checked between batches so shutdown never has to wait for a long drain.
    """
    total = 0
    for _ in range(MAX_BATCHES_PER_SWEEP):
        if stop is not None and stop.is_set():
            break
        with SessionLocal() as db:
            n = expire_due_holds(db, batch_size=DEFAULT_BATCH_SIZE)
        total += n
        if n < DEFAULT_BATCH_SIZE:
            break
    return total


async def expiry_loop(interval: float, stop_async: asyncio.Event, stop_thread: threading.Event) -> None:
    logger.info("hold expiry worker started (every %ss)", interval)
    while not stop_async.is_set():
        try:
            expired = await asyncio.to_thread(sweep_once, stop_thread)  # DB work off the event loop
            if expired:
                logger.info("expired %d hold(s)", expired)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("hold expiry sweep failed; will retry")  # worker keeps running
        try:
            await asyncio.wait_for(stop_async.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass


@asynccontextmanager
async def expiry_lifespan(app: FastAPI):
    interval = _sweep_interval()  # fail fast on a bad setting
    stop_async = asyncio.Event()
    stop_thread = threading.Event()
    task = asyncio.create_task(expiry_loop(interval, stop_async, stop_thread), name="hold-expiry")
    try:
        yield
    finally:
        stop_thread.set()
        stop_async.set()
        try:
            # Let an already-running sweep finish its current batch instead of abandoning it.
            await asyncio.wait_for(asyncio.shield(task), timeout=SHUTDOWN_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            logger.warning("expiry sweep still running after %ss; cancelling wait", SHUTDOWN_TIMEOUT_SECONDS)
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        logger.info("hold expiry worker stopped")
