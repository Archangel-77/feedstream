import asyncio
import contextlib
import json
import logging
import signal
import time
import uuid
from typing import cast

import tenacity
import websockets
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession
from websockets.exceptions import ConnectionClosed

from feedstream.database import AsyncSessionLocal
from feedstream.logging_config import configure_logging
from feedstream.models import Event
from feedstream.observability.metrics import (
    METRIC_EVENTS_INGESTED_TOTAL,
    observe_ingestion_latency,
    set_worker_state,
)
from feedstream.observability.tracing import new_trace_id, set_ingestion_trace_id
from feedstream.redis_client import get_redis_client
from feedstream.settings import settings
from feedstream.worker_metrics import start_metrics_server

logger = logging.getLogger(__name__)

AIS_WS_URL = "wss://stream.aisstream.io/v0/stream"

_shutdown = asyncio.Event()


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 5, timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.failure_count = 0
        self.last_failure_time: float | None = None
        self.state = "CLOSED"

    def _guard(self):
        if self.state == "OPEN":
            if self.last_failure_time and (time.time() - self.last_failure_time) > self.timeout:
                self.state = "HALF_OPEN"
            else:
                raise Exception("Circuit breaker is OPEN")

    def call(self, func, *args, **kwargs):
        self._guard()
        try:
            result = func(*args, **kwargs)
            self._success()
            return result
        except Exception as exc:
            self._failure()
            if self.state == "OPEN":
                raise Exception("Circuit breaker is OPEN") from None
            raise exc

    async def acall(self, func, *args, **kwargs):
        """Await ``func`` through the breaker so real handshake failures count."""
        self._guard()
        try:
            result = await func(*args, **kwargs)
            self._success()
            return result
        except Exception as exc:
            self._failure()
            if self.state == "OPEN":
                raise Exception("Circuit breaker is OPEN") from None
            raise exc

    def _success(self):
        self.failure_count = 0
        self.state = "CLOSED"

    def _failure(self):
        self.failure_count += 1
        self.last_failure_time = time.time()
        if self.failure_count >= self.failure_threshold:
            self.state = "OPEN"

    def check_state(self):
        if (
            self.state == "OPEN"
            and self.last_failure_time
            and time.time() - self.last_failure_time > self.timeout
        ):
            self.state = "HALF_OPEN"
        return self.state


ais_circuit_breaker = CircuitBreaker()


def _handle_signal() -> None:
    logger.info("Shutdown signal received, stopping worker...")
    request_shutdown()


def _install_signal_handlers() -> None:
    """Install SIGINT/SIGTERM handlers, tolerating platforms without asyncio support.

    Windows' ProactorEventLoop does not implement ``add_signal_handler``, so the
    worker crashed at startup there. Fall back to the synchronous API.
    """
    signals = (signal.SIGINT, signal.SIGTERM)
    try:
        loop = asyncio.get_running_loop()
        for sig in signals:
            loop.add_signal_handler(sig, _handle_signal)
        return
    except (NotImplementedError, AttributeError, RuntimeError):
        logger.debug("asyncio signal handlers unavailable; using signal.signal")

    for sig in signals:
        try:
            signal.signal(sig, lambda *_: _handle_signal())
        except (ValueError, OSError):
            logger.debug("Could not install handler for signal %s", sig)


def request_shutdown() -> None:
    """Ask the ingest loop to stop (used by signal handlers and embedded mode)."""
    _shutdown.set()


async def run(*, install_signal_handlers: bool = True) -> None:
    if install_signal_handlers:
        _install_signal_handlers()

    start_metrics_server(port=settings.worker_metrics_port)
    set_worker_state("retrying")
    logger.info(
        "Worker started",
        extra={"env": settings.app_env, "metrics_port": settings.worker_metrics_port},
    )
    await ingest_loop()
    set_worker_state("disconnected")
    logger.info("Worker stopped cleanly")


@tenacity.retry(
    stop=tenacity.stop_after_attempt(10),
    wait=tenacity.wait_random_exponential(multiplier=1, max=60),
    retry=tenacity.retry_if_exception_type((ConnectionClosed, OSError)),
    reraise=True,
)
async def _connect_and_consume_with_retry() -> None:
    """Connect and consume, retrying on drops and connection timeouts."""
    await _connect_and_consume()


INITIAL_RETRY_DELAY_SECONDS = 10.0
MAX_RETRY_DELAY_SECONDS = 300.0


async def _sleep_or_shutdown(delay: float) -> None:
    """Sleep, but wake immediately if shutdown is requested."""
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(_shutdown.wait(), timeout=delay)


async def ingest_loop() -> None:
    delay = INITIAL_RETRY_DELAY_SECONDS
    while not _shutdown.is_set():
        try:
            set_worker_state("retrying")
            await _connect_and_consume_with_retry()
        except Exception as exc:
            set_worker_state("disconnected")
            # The upstream rejects bursty reconnects with HTTP 429, so back off
            # exponentially (capped) instead of hammering it every few seconds.
            logger.error(
                "Ingestion error: %s; retrying in %.0fs",
                exc,
                delay,
                extra={"retry_delay_seconds": delay},
            )
            await _sleep_or_shutdown(delay)
            delay = min(delay * 2, MAX_RETRY_DELAY_SECONDS)
        else:
            # Reached the upstream and the stream ended; start fresh next time.
            delay = INITIAL_RETRY_DELAY_SECONDS


async def _connect_and_consume() -> None:
    subscribe_msg = json.dumps(
        {
            "APIKey": settings.ais_api_key,
            "BoundingBoxes": [[[-90, -180], [90, 180]]],
        }
    )

    logger.info("Connecting to AIS stream at %s", AIS_WS_URL)

    async def connect_func():
        # The upstream handshake regularly takes 20-30s, well past the
        # websockets default of 10s, so the timeout must be configurable.
        return await websockets.connect(
            AIS_WS_URL,
            open_timeout=settings.ais_open_timeout_seconds,
        )

    ws = await ais_circuit_breaker.acall(connect_func)
    async with ws as ws_conn:
        set_worker_state("connected")
        await ws_conn.send(subscribe_msg)
        logger.info("Subscribed to global AIS feed")

        async for message in ws_conn:
            if _shutdown.is_set():
                break

            started_at = time.perf_counter()
            trace_id = new_trace_id()
            set_ingestion_trace_id(trace_id)

            if isinstance(message, str):
                raw = message
            elif isinstance(message, memoryview):
                raw = bytes(message).decode()
            else:
                raw = message.decode()

            event_dict = parse_ais_message(raw)
            if event_dict:
                async with AsyncSessionLocal() as session:
                    status = await write_event(session, event_dict)
                    METRIC_EVENTS_INGESTED_TOTAL.labels(
                        source=event_dict["source"],
                        event_type=event_dict["event_type"],
                        status=status,
                    ).inc()
                    observe_ingestion_latency(event_dict["source"], started_at)


def parse_ais_message(raw: str) -> dict | None:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Received non-JSON message, skipping")
        return None

    message_type = data.get("MessageType", "unknown")
    if message_type == "SubscriptionConfirmation":
        # Control message acknowledging the subscription; not an AIS event.
        return None
    mmsi = str(data.get("MetaData", {}).get("MMSI", ""))
    time_utc = data.get("MetaData", {}).get("time_utc", "")
    dedup_key = f"{mmsi}:{message_type}:{time_utc}" if mmsi and time_utc else None

    return {
        "id": uuid.uuid4(),
        "source": "aisstream",
        "event_type": message_type,
        "payload": data,
        "dedup_key": dedup_key,
    }


async def write_event(session: AsyncSession, event_dict: dict) -> str:
    if not event_dict.get("dedup_key"):
        # Events without MMSI or time_utc cannot produce a dedup key. The
        # column is NOT NULL, so skip them instead of crashing the loop.
        logger.warning(
            "Skipping event with missing dedup key (no MMSI or time_utc)",
            extra={"event_type": event_dict.get("event_type")},
        )
        return "rejected"

    stmt = insert(Event).values(**event_dict).on_conflict_do_nothing(index_elements=["dedup_key"])
    result = await session.execute(stmt)
    await session.commit()

    if cast(CursorResult, result).rowcount > 0:
        redis_client_instance = await get_redis_client()
        await redis_client_instance.delete_pattern("events:*")
        logger.debug(
            "Ingested event and invalidated cache",
            extra={"event_type": event_dict.get("event_type")},
        )
        return "inserted"

    logger.debug(
        "Duplicate event skipped",
        extra={"event_type": event_dict.get("event_type")},
    )
    return "duplicate"


if __name__ == "__main__":
    configure_logging(settings.log_level)
    asyncio.run(run())
