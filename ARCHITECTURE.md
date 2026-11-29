# feedstream Architecture

## System Overview

`feedstream` ingests live AIS maritime events, stores them durably, serves query APIs, and exposes operational telemetry for monitoring.

```mermaid
flowchart LR
    subgraph Upstream
        A[AIS WebSocket Stream]
    end

    subgraph Ingestion
        B[Worker Process]
        CB[Circuit Breaker]
        RT[Retry with Backoff]
    end

    subgraph Storage
        C[(PostgreSQL)]
        D[(Redis Cache)]
    end

    subgraph API
        E[FastAPI Service]
    end

    subgraph Observability
        P[Prometheus]
        G[Grafana]
    end

    F[Client] --> E
    A --> B
    B --> RT
    RT --> CB
    CB --> C
    B --> D
    E --> C
    E --> D
    E --> P
    B --> P
    P --> G
```

## Data Flow

1. Worker consumes AIS events from upstream WebSocket feed.
2. Worker normalizes event shape and computes `dedup_key`.
3. Worker writes to Postgres with idempotent insert semantics.
4. Worker invalidates relevant Redis cache keys after successful writes.
5. API queries Postgres and returns filtered, cursor-paginated responses.
6. API caches hot query responses in Redis with TTL.
7. Prometheus scrapes metrics from API and worker; Grafana visualizes trends.

## Component Notes

### 1. Upstream source (AIS stream)

- Purpose: external real-time event source.
- Typical failures: disconnects, throttling, malformed payloads.
- Observability: upstream connection status metrics and structured error logs.

### 2. Ingestion worker

- Purpose: resilient consumption, validation, dedup, and persistence.
- Typical failures: upstream drops, transient DB/network failures, backpressure.
- Observability: ingest counters, latency histograms, worker state gauge (`connected`, `retrying`, `disconnected`), retry/circuit-breaker event logs.

### 3. PostgreSQL

- Purpose: source of truth for events and time-range queries.
- Typical failures: connection exhaustion, slow queries, lock/contention issues.
- Observability: query latency histogram, connection pool metrics, retention-delete metrics.

### 4. Redis cache

- Purpose: reduce read latency and database pressure on hot endpoints.
- Typical failures: cache misses, unavailable Redis, stale keys.
- Observability: cache hit/miss counters, cache invalidation counters, fallback-to-DB logs.

### 5. API service (FastAPI)

- Purpose: serve query endpoints, docs, metrics, and debug stats.
- Typical failures: rate-limit abuse, invalid query params, dependency outages.
- Observability: request latency histogram by endpoint, status code counters, request ID correlation in all logs.

### 6. Observability stack (Prometheus + Grafana)

- Purpose: monitor health, performance, and incident diagnostics.
- Typical failures: scrape gaps, dashboard drift, missing labels.
- Observability: scrape success metrics and dashboard-level alerts (if configured).

## Reliability Patterns

- Idempotency: unique `dedup_key` prevents duplicate writes.
- Retry: exponential backoff with jitter for dropped connections and handshake timeouts.
- Circuit breaker: wraps the WebSocket handshake, so repeated connect failures open it for 60 s.
- Handshake timeout: the upstream handshake takes 20-30s, so `open_timeout` is configurable (`AIS_OPEN_TIMEOUT_SECONDS`, default 60) instead of the 10s library default.
- Graceful shutdown: `SIGTERM` stops consumption and the worker exits after the current message; each event is committed in its own transaction, so there is no partially applied batch.
- Retention: scheduled cleanup controls table growth.
- Cache isolation: Redis failures fail fast (1s timeout) and bypass the cache for a cooldown, so an outage degrades to Postgres reads instead of stalling writes.

## Security and Operations

- Secrets loaded from environment/platform secret store.
- Debug endpoints protected via token header.
- Rate limits on public API routes to reduce abuse.
- Structured logs with correlation IDs for traceability.

## Trade-offs

- Eventual freshness with caching TTL vs immediate consistency.
- Cursor pagination complexity vs stable performance at scale.
- Simpler single worker process vs distributed consumer group complexity.

## Deployment profiles

- **Fly.io** ([`fly.toml`](fly.toml)): one process per role (`app`, `worker`, `retention`), each independently scalable and restartable. Requires a paid plan.
- **Render free** ([`render.yaml`](render.yaml)): one process running all three via `ENABLE_EMBEDDED_WORKER` / `ENABLE_EMBEDDED_RETENTION`. The API remains stateless; the embedded worker and retention job share its event loop and shut down through the FastAPI lifespan.

The embedded mode changes where the loop runs, not what it does: same `ingest_loop`, same dedup path, same metrics.

## Related Docs

- ADRs: `docs/adr/`
- Deployment config: `fly.toml`
- Compose stack: `docker-compose.yml`
