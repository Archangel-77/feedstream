# feedstream

> Production-grade real-time AIS maritime data ingestion, storage, querying, caching, and observability platform.

[![CI](https://github.com/Archangel-77/feedstream/actions/workflows/ci.yml/badge.svg)](https://github.com/Archangel-77/feedstream/actions/workflows/ci.yml)
[![Deploy](https://github.com/Archangel-77/feedstream/actions/workflows/deploy-render.yml/badge.svg)](https://github.com/Archangel-77/feedstream/actions/workflows/deploy-render.yml)

## Deployment status

**Live:** <https://feedstream-wnoj.onrender.com> · [docs](https://feedstream-wnoj.onrender.com/docs) · [health](https://feedstream-wnoj.onrender.com/healthz) · [metrics](https://feedstream-wnoj.onrender.com/metrics)

Hosted on Render's free tier — the API, ingestion worker, and retention job run in one process — with Postgres on Neon (Frankfurt). Ingestion is live AIS data, not a seed set; the instance sleeps after 15 minutes without traffic, so the first request after idle takes about a minute. See [Free deployment](#free-deployment-render--neon) and [ADR 0006](docs/adr/0006-free-tier-single-process-deployment.md) for the trade-offs.

Everything here also runs locally with Docker Compose — no hosted environment is required to run, test, or review the project.

**Architecture Documentation:** [ARCHITECTURE.md](ARCHITECTURE.md)

## Project Status

This project follows a six-week build plan (see [PLAN.md](PLAN.md)). Current progress:

| Week | Focus | Status |
| --- | --- | --- |
| 0 | Repo scaffold, CI, Postgres + Redis via Compose | ✅ |
| 1 | Vertical slice: API + worker + DB + first migration | ✅ |
| 2 | Worker hardening: dedup, retry/backoff, circuit breaker, graceful shutdown | ✅ |
| 3 | Query API: filters, cursor pagination, Redis caching, rate limiting | ✅ |
| 4 | Observability: Prometheus, Grafana, request tracing, `/debug/stats`, first ADR | ✅ |
| 5 | Deployment, retention job, production secrets | ✅ deployed on Render + Neon (free tier); configuration for both profiles |
| 6 | Polish, ADRs, blog write-ups | ✅ README, ARCHITECTURE, 6 ADRs, dashboard screenshot, blog article drafted; external publishing pending |

---

# Overview

`feedstream` is a production-oriented backend system designed to ingest, process, store, and serve real-time maritime AIS (Automatic Identification System) vessel tracking data.

Unlike traditional CRUD portfolio projects, feedstream focuses on the operational concerns that real-world backend engineers encounter daily:

* Continuous ingestion of external event streams
* Fault tolerance and recovery
* Idempotent processing
* Query performance at scale
* Caching strategies
* Service observability
* Production deployment
* Data retention management
* Monitoring and diagnostics

The project was intentionally designed to resemble a service that could run continuously in production rather than a demonstration application.

---

# Why AIS Maritime Data?

AIS (Automatic Identification System) is used worldwide by vessels to broadcast information such as:

* Vessel identity
* Position
* Heading
* Speed
* Navigation status
* Voyage information

AIS streams create an excellent backend engineering problem because they are:

* Real-time
* High volume
* Continuously generated
* Operationally important
* Prone to duplicate and replay events
* Sensitive to network interruptions

This makes AIS data a significantly more realistic engineering challenge than commonly used portfolio datasets such as weather feeds, cryptocurrency prices, or static datasets.

---

# Project Goals

The primary objective of feedstream is to demonstrate competence across the complete backend engineering lifecycle:

## Data Ingestion

Consume real-time maritime events from an external upstream source.

## Persistence

Store events durably with strong consistency guarantees.

## Reliability

Remain operational despite:

* Network interruptions
* Upstream instability
* Process restarts
* Duplicate events

## Performance

Provide low-latency query endpoints through:

* Database indexing
* Efficient pagination
* Redis caching

## Observability

Expose meaningful telemetry through:

* Metrics
* Structured logs
* Request tracing
* Operational dashboards

## Deployment

Run as a publicly accessible cloud service with automated deployment workflows.

---

# Quickstart

Get the service running locally in under five minutes.

```bash
# 1. Clone and enter
git clone https://github.com/Archangel-77/feedstream.git
cd feedstream

# 2. Start Postgres + Redis (and optionally Prometheus + Grafana)
docker compose up -d postgres redis

# 3. Install with dev extras
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 4. Apply database migrations
alembic upgrade head

# 5. Run the API (terminal 1)
uvicorn feedstream.main:app --reload

# 6. Run the ingestion worker (terminal 2)
python -m feedstream.worker
```

Once running, the service is available at:

| URL | Purpose |
| --- | --- |
| http://localhost:8000/ | Landing page |
| http://localhost:8000/docs | Interactive Swagger UI |
| http://localhost:8000/healthz | Liveness probe |
| http://localhost:8000/metrics | Prometheus scrape target |
| http://localhost:3000 | Grafana (admin / admin) |
| http://localhost:9090 | Prometheus |

> The worker requires an `AIS_API_KEY` for the upstream WebSocket feed. Without it the worker will log authentication errors and stay disconnected — the API and tests still work.

---

# Configuration

All runtime configuration is loaded via [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) from environment variables (or a local `.env` file in development). Production secrets are injected by the platform - the Render dashboard for the free profile, `fly secrets` for the paid one - and are never committed.

| Variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+asyncpg://feedstream:feedstream@localhost:5433/feedstream` | Async SQLAlchemy DSN |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis DSN (DB 0 for cache, DB 1 for rate-limit storage) |
| `REDIS_SOCKET_TIMEOUT_SECONDS` | `1.0` | Connect/command timeout so a dead cache cannot stall requests |
| `REDIS_FAILURE_COOLDOWN_SECONDS` | `30` | How long to bypass Redis after a failure before retrying |
| `RATE_LIMIT_STORAGE_URI` | *(derived from `REDIS_URL`)* | Rate-limit backend; `memory://` on single-instance deployments avoids a blocking Redis call |
| `AIS_API_KEY` | *(empty)* | API key for the upstream AIS WebSocket feed |
| `AIS_OPEN_TIMEOUT_SECONDS` | `60` | WebSocket handshake timeout; the upstream handshake regularly takes 20-30s |
| `APP_ENV` | `development` | `development` / `staging` / `production` |
| `LOG_LEVEL` | `INFO` | Application log level |
| `DEBUG_STATS_TOKEN` | `local-dev-token` | Bearer-style token required to call `/debug/stats` |
| `ENABLE_METRICS` | `true` | Expose the `/metrics` endpoint |
| `ENABLE_DOCS` | `true` | Expose `/docs`, `/redoc`, and `/openapi.json` |
| `ENABLE_EMBEDDED_WORKER` | `false` | Run the ingestion worker inside the API process (single-service hosts) |
| `ENABLE_EMBEDDED_RETENTION` | `false` | Run the retention job inside the API process (single-service hosts) |
| `RUN_MIGRATIONS_ON_START` | `false` | Apply migrations before binding the port, for platforms without a pre-deploy hook |
| `WORKER_METRICS_PORT` | `9100` | Port the worker's Prometheus `/metrics` endpoint listens on |
| `RETENTION_DAYS` | `30` | Events older than this are purged by the retention job |
| `RETENTION_BATCH_SIZE` | `5000` | Maximum rows deleted per retention run |
| `RETENTION_INTERVAL_MINUTES` | `1440` | How often the retention job runs |
| `PUBLIC_BASE_URL` | `http://localhost:8000` | Used in OpenAPI server URL |
| `GITHUB_REPO_URL` | `https://github.com/Archangel-77/feedstream` | Linked from the landing page |

---

# Core Features

## Real-Time Event Ingestion

A dedicated worker process connects to the AIS stream and continuously receives incoming vessel events.

Features include:

* Async event processing
* Continuous stream consumption
* Event normalization
* Database persistence
* Clean shutdown handling
* Operational metrics

The worker operates independently from the API service, preventing ingestion failures from affecting user-facing endpoints.

The upstream WebSocket handshake is slow (observed 19-31s from this machine), well past the `websockets` default of 10s. The worker therefore sets `open_timeout` from `AIS_OPEN_TIMEOUT_SECONDS` (default 60) and treats handshake timeouts like dropped connections: they are retried with backoff and counted by the circuit breaker. A bare connect would fail permanently.

---

## Idempotent Event Processing

Duplicate events are inevitable in distributed systems.

Feedstream prevents duplicate storage using:

* Deterministic `dedup_key`
* PostgreSQL unique constraints
* `ON CONFLICT DO NOTHING`

This ensures that:

* Replayed events are ignored
* Worker restarts remain safe
* Network retries do not create duplicate rows

Example:

```sql
INSERT INTO events (...)
ON CONFLICT (dedup_key) DO NOTHING;
```

---

## Resilient Connectivity

External systems fail.

The ingestion worker includes:

### Exponential Backoff

Retries start at 10 s and double to a 300 s ceiling. The delay resets after a connection succeeds, and the sleep wakes immediately on shutdown.

Benefits:

* Prevents retry storms
* Reduces upstream pressure (the upstream answers bursty reconnects with `HTTP 429`)
* Improves system stability

### Jitter

Randomized retry delays prevent synchronized reconnect behavior.

### Handshake Timeout

The upstream handshake takes 19-31 s, so the client sets `open_timeout` explicitly (`AIS_OPEN_TIMEOUT_SECONDS`, default 60). With the library default of 10 s, every connection attempt failed before the upgrade completed - and the retry policy did not match timeouts, so the failure was silent.

### Circuit Breaker

Repeated connection failures open the breaker for 60 s before another attempt. The breaker wraps the awaited handshake (`acall`), so a timeout counts as a failure; wrapping a coroutine-returning function marked every attempt as a success.

Benefits:

* Prevents endless failure loops
* Protects upstream resources
* Creates predictable recovery behavior

---

## Graceful Shutdown

When the process receives a termination signal:

1. Stop accepting new work
2. Complete current batch processing
3. Flush pending writes
4. Close connections cleanly
5. Exit safely

This prevents:

* Partial writes
* Lost events
* Corrupted state

---

# API

Feedstream exposes a FastAPI-powered REST interface. All routes are tagged `ops` (operational) or `events` (data) in the OpenAPI schema.

## Endpoints

| Method | Path | Auth | Rate Limit | Purpose |
| --- | --- | --- | --- | --- |
| `GET` | `/` | none | n/a | Landing page (HTML) |
| `GET` | `/healthz` | none | 1000 / hour | Liveness probe |
| `GET` | `/events` | none | 100 / minute | Query events with filters and cursor pagination |
| `GET` | `/metrics` | none | 1000 / hour | Prometheus scrape target |
| `GET` | `/debug/stats` | `X-Debug-Token` header | 1000 / hour | Worker state, cache stats, DB pool stats |
| `GET` | `/docs` | n/a | 1000 / hour | Interactive Swagger UI (`ENABLE_DOCS=true`) |
| `GET` | `/redoc` | n/a | 1000 / hour | ReDoc UI (`ENABLE_DOCS=true`) |
| `GET` | `/openapi.json` | n/a | 1000 / hour | OpenAPI 3.x schema (`ENABLE_DOCS=true`) |

Rate limits are enforced with [slowapi](https://github.com/laurentS/slowapi), backed by Redis (DB 1) so limits are shared across API replicas.

---

## Health Check

```http
GET /healthz
```

Used by:

* Load balancers
* Deployment platforms
* Monitoring systems

---

## Event Queries

```http
GET /events
```

Supports filtering by:

* Source
* Event type
* Time range

Example:

```http
GET /events?source=ais&limit=100
```

Real response shape:

```bash
curl "http://localhost:8000/events?limit=1"
```

```json
{
  "events": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "source": "aisstream",
      "event_type": "PositionReport",
      "payload": {
        "MessageType": "PositionReport",
        "MetaData": {
          "MMSI": 257012340,
          "time_utc": "2026-07-22 10:14:02"
        },
        "Message": {
          "Latitude": 51.95,
          "Longitude": 4.12,
          "SOG": 12.4,
          "COG": 87.5
        }
      },
      "received_at": "2026-07-22T10:14:02Z",
      "dedup_key": "mmsi:257012340:PositionReport:2026-07-22 10:14:02"
    }
  ],
  "next_cursor": "MjAyNi0wNy0yMlQxMDoxNDowMjo1NTBlODQwMC1lMjliLTQxZDQtYTcxNi00NDY2NTU0NDAwMDA=",
  "has_more": true,
  "total_count": 1500
}
```

---

## Cursor-Based Pagination

Instead of offset pagination:

```http
?page=500
```

Feedstream uses cursor pagination:

```http
?cursor=abc123
```

Benefits:

* Consistent performance
* Stable ordering
* Better scalability
* Reduced database overhead

---

## OpenAPI Documentation

FastAPI automatically generates interactive documentation.

Features include:

* Endpoint descriptions
* Request schemas
* Response schemas
* Example payloads
* Validation rules

Available at:

```text
/docs
```

---

# Data Model

The core storage entity is the Event model.

```text
Event
├── id
├── source
├── event_type
├── payload
├── received_at
└── dedup_key
```

Field descriptions:

| Field       | Purpose                  |
| ----------- | ------------------------ |
| id          | Internal identifier      |
| source      | Event source             |
| event_type  | AIS event category       |
| payload     | Original event data      |
| received_at | Ingestion timestamp      |
| dedup_key   | Duplicate prevention key |

---

# Caching Strategy

Feedstream uses Redis to reduce database load on frequently requested queries.

## Cache Workflow

Request arrives

↓

Check Redis

↓

Cache hit → return cached response

OR

↓

Cache miss → query PostgreSQL

↓

Store result in Redis

↓

Return response

---

## Cache Invalidation

When new events are stored:

* Relevant cache entries are invalidated
* Fresh queries rebuild cache state

This balances:

* Performance
* Data freshness
* Operational simplicity

## Redis outage behaviour

The cache is not a hard dependency:

* Socket connects and commands time out after `REDIS_SOCKET_TIMEOUT_SECONDS` (default 1s), so an unreachable Redis cannot stall a query or an ingest write.
* After a failure, the client skips Redis for `REDIS_FAILURE_COOLDOWN_SECONDS` (default 30s) and serves straight from Postgres; the 5-minute TTL remains the consistency safety net.
* Invalidation uses `SCAN`, never `KEYS`, so it cannot block the Redis event loop.

Without these guards a dead Redis cost ~2s per ingested event (measured), throttling ingestion from ~76 events/s to ~0.5.

---

# Observability

One of the primary goals of feedstream is operational visibility.

Every major component exposes telemetry.

---

## Metrics

Prometheus metrics include:

### Ingestion Metrics

* Events ingested
* Events rejected
* Event latency

### API Metrics

* Request count
* Request duration
* Response status codes

### Cache Metrics

* Cache hits
* Cache misses
* Cache invalidations

### Worker Metrics

* Connected state
* Retry state
* Circuit breaker state

### Database Metrics

* Pool utilization
* Query latency

---

## Prometheus

Metrics endpoint:

```http
GET /metrics
```

Prometheus periodically scrapes:

* API metrics
* Worker metrics
* System health indicators

---

## Grafana Dashboards

![Feedstream Observability dashboard showing ingestion rate, ingestion and query p95 latency, worker state, cache hit ratio, and DB pool usage](docs/images/grafana-dashboard.png)

Captured from the local stack while the worker was ingesting live AIS data (the six provisioned panels, ~90 events/s, ingestion p95 ≈ 4.9 ms, query p95 ≈ 9 ms).

Grafana provides visualization for:

* Event throughput
* Query latency
* Error rates
* Retry frequency
* Cache performance
* Database health

The dashboard JSON is committed under [`ops/grafana/dashboards/feedstream.json`](ops/grafana/dashboards/feedstream.json) and is auto-provisioned by Grafana on first boot — see [Quickstart](#quickstart) for the local URL.

---

## Structured Logging

Feedstream uses structured JSON logging via [`python-json-logger`](https://github.com/nhairs/python-json-logger). Every log record contains:

```json
{
  "timestamp": "...",
  "level": "INFO",
  "event": "event_ingested",
  "correlation_id": "..."
}
```

Benefits:

* Machine-readable logs
* Better searchability
* Easier incident investigation

---

## Request Tracing

Each request receives a unique identifier.

Example:

```text
X-Request-ID: 4f5f7f8f...
```

The identifier propagates through:

* API logs
* Worker logs
* Error reports

This enables end-to-end traceability.

---

# Security

Feedstream follows basic production security practices.

## Secrets Management

Secrets are never committed.

Production secrets are loaded from:

* Fly.io secret store
* Environment variables

---

## Rate Limiting

Public endpoints are protected against abuse through request rate limits.

Benefits:

* Protects infrastructure
* Prevents scraping
* Reduces accidental overload

---

## Protected Diagnostics

Administrative endpoints require authentication.

Examples:

```http
GET /debug/stats
```

These endpoints expose:

* Worker state
* Cache statistics
* Internal metrics

---

# Data Retention

AIS streams generate data continuously.

Without retention policies, storage grows indefinitely.

Feedstream includes scheduled cleanup jobs that:

* Remove old records
* Control database growth
* Maintain predictable operational costs

Retention rules are configurable.

---

# Technology Stack

## Backend

* Python 3.11+ (tested on 3.11 and 3.13; the container image uses 3.13)
* [FastAPI](https://fastapi.tiangolo.com/) (async)
* [SQLAlchemy 2.x](https://docs.sqlalchemy.org/) with the async asyncpg driver
* [Pydantic v2](https://docs.pydantic.dev/) and `pydantic-settings`
* [uvicorn](https://www.uvicorn.org/) ASGI server

## Ingestion

* [`websockets`](https://websockets.readthedocs.io/) for the upstream AIS WebSocket
* [`tenacity`](https://tenacity.readthedocs.io/) for retry with exponential backoff + jitter
* In-process circuit breaker (see [`CircuitBreaker` in `worker.py`](src/feedstream/worker.py))

## Storage

* PostgreSQL 16 locally, 18 on Neon (Alembic-managed schema, `ON CONFLICT (dedup_key) DO NOTHING` for idempotency)
* Redis 7 locally / Valkey 8 on Render Key Value (response cache with TTL; rate-limit storage is configurable)

## API and Resilience

* [`slowapi`](https://github.com/laurentS/slowapi) for per-endpoint rate limiting (Redis or in-process, see `RATE_LIMIT_STORAGE_URI`)
* Cursor-based pagination over `(received_at, id)` for stable ordering

## Observability

* [Prometheus](https://prometheus.io/) (`prometheus-client`) metrics exposed at `/metrics`
* [Grafana](https://grafana.com/) dashboard provisioned from `ops/grafana/dashboards/`
* Structured JSON logging via `python-json-logger`
* Request-ID propagation middleware for end-to-end correlation

## Infrastructure

* Docker + Docker Compose for local Postgres, Redis, Prometheus, and Grafana
* [Render](https://render.com) free web service + [Neon](https://neon.com) for the public demo: one process running `app`, `worker`, and `retention` together
* [Fly.io](https://fly.io) configuration for the paid profile (three processes: `app`, `worker`, `retention`)
* GitHub Actions: CI on every push, deploy after CI via the Render deploy hook

## Tooling

* [Pytest](https://docs.pytest.org/) + `pytest-asyncio` + `httpx`
* [Ruff](https://docs.astral.sh/ruff/) (lint + format)
* [MyPy](https://mypy.readthedocs.io/) (lenient)
* [Alembic](https://alembic.sqlalchemy.org/) for schema migrations
* GitHub Actions for CI and deployment
* [Pre-commit](https://pre-commit.com/) for local hooks

---

# Deployment

Two deployment profiles are supported. Both run the same image; the difference is how many processes the platform gives you.

| Profile | Cost | Processes | Config |
| --- | --- | --- | --- |
| Render free + Neon | $0, no card | API + worker + retention in one process | [`render.yaml`](render.yaml) — **deployed** |
| Fly.io | paid (no free tier) | `app`, `worker`, `retention` separately | [`fly.toml`](fly.toml) |

**Deployed live** at <https://feedstream-wnoj.onrender.com>. The Fly.io configuration remains as the paid, multi-process profile.

## Free deployment (Render + Neon)

Requires a free [Render](https://render.com) account and a free [Neon](https://neon.com) account. Neither needs a payment method. The full step-by-step, with expected outputs and failure triage, is in [docs/plans/free-launch-plan.md](docs/plans/free-launch-plan.md).

1. **Create the database (Neon).** New project -> copy the connection string. Rewrite it for SQLAlchemy's async driver:
   `postgresql+asyncpg://USER:PASSWORD@HOST/DBNAME?ssl=require`
   (asyncpg spells TLS `ssl`, not `sslmode`; URL-encode `@` as `%40` and `%` as `%25`).
2. **Create the services (Render).** New -> *Blueprint* -> select this repo. Render reads [`render.yaml`](render.yaml), then asks for `DATABASE_URL` and `AIS_API_KEY`. It generates `DEBUG_STATS_TOKEN` and wires `REDIS_URL` to a free Key Value instance automatically.
3. **Wait for the first build**, then open the assigned URL (this deployment is at <https://feedstream-wnoj.onrender.com/healthz>). Update `PUBLIC_BASE_URL` in [`render.yaml`](render.yaml) if Render assigns a different subdomain, and push so the blueprint re-syncs.

The blueprint sets `ENABLE_EMBEDDED_WORKER=true` and `ENABLE_EMBEDDED_RETENTION=true` so the ingestion loop and the row-purge job run inside the API process - free plans allow only one service.

### What the free tier means for behaviour

- **The service sleeps after 15 minutes without traffic.** The first request after that takes about a minute to wake, then ingestion resumes.
- **Ingestion runs while the service is warm**, so the data you see is genuinely live rather than a stale import.
- **Render's free Postgres expires after 30 days**, which is why the blueprint uses Neon instead. Render also allows one free Key Value instance, and its data is in-memory only - acceptable because it is only a cache.
- **No keep-alive pinger is configured.** Keeping the service awake 24/7 would consume the whole 750 instance-hour monthly allowance and generate constant egress to Neon.

## Process layout

When deployed with `fly.toml`, Fly runs three processes from a single image:

| Process | Command | Purpose |
| --- | --- | --- |
| `app` | `uvicorn feedstream.main:app --host 0.0.0.0 --port 8080` | Public FastAPI service |
| `worker` | `python -m feedstream.worker` | AIS ingestion, dedup, cache invalidation |
| `retention` | `python -m feedstream.retention` | Periodic row-purge job |

Each process scales and restarts independently. Only the `worker` writes events; `app` reads from Postgres and Redis. The worker's Prometheus endpoint listens on `WORKER_METRICS_PORT` (9100) and is deliberately not published publicly - Prometheus scrapes it over Fly's private network at `feedstream.internal:9100`.

## First-time setup (Fly.io, paid)

Before the Deploy workflow can succeed:

```bash
# 0. Install the CLI and sign in (Windows: pwsh -Command "iwr https://fly.io/install.ps1 -useb | iex")
fly auth login

# 1. Create the app. The name must be globally unique; if you use another name,
#    update `app` and PUBLIC_BASE_URL in fly.toml.
fly apps create feedstream

# 2. Managed Postgres (cheapest plan is Dev-256), then attach it
fly mpg create --name feedstream-db --region ams --plan Dev-256
fly mpg attach <cluster-id> --app feedstream        # sets DATABASE_URL in libpq form

# 3. Rewrite DATABASE_URL for SQLAlchemy's asyncpg driver
fly secrets set -a feedstream \
  DATABASE_URL="postgresql+asyncpg://USER:PASSWORD@HOST:5432/DBNAME"
#    - asyncpg spells TLS as ?ssl=require, not ?sslmode=require
#    - URL-encode special characters in the password (%40 for @, %25 for %)

# 4. Redis (Upstash, provisioned inside your org)
fly redis create
fly redis status <redis-name>                       # copy the redis:// URL
fly secrets set -a feedstream REDIS_URL="redis://..."

# 5. Application secrets
fly secrets set -a feedstream AIS_API_KEY=... DEBUG_STATS_TOKEN=...

# 6. Deploy token for GitHub Actions; copy the whole "FlyV1 fm2_..." string
fly tokens create deploy -a feedstream -x 2160h
gh secret set FLY_API_TOKEN --repo Archangel-77/feedstream

# 7. Deploy
gh workflow run deploy.yml
```

Alternatively, point `DATABASE_URL`/`REDIS_URL` at any reachable Postgres/Redis (Neon, Supabase, Upstash) - Fly only needs the app itself and the secrets.

Once one deploy succeeds, restore automatic deploys by adding the `push: branches: ["main"]` trigger back to [`deploy.yml`](.github/workflows/deploy.yml).

## Health checks

Fly performs an HTTP check against `/healthz` every 10 seconds with a 2-second timeout and 10-second grace period. A failing check triggers a new release of the `app` process.

## Secrets

Production secrets are managed with `fly secrets set` and injected as environment variables. Nothing sensitive is checked in. Required secrets: `DATABASE_URL`, `REDIS_URL`, `AIS_API_KEY`, `DEBUG_STATS_TOKEN`. The full set of variables is documented in [Configuration](#configuration).

## Migrations

`alembic upgrade head` runs as the Fly `[deploy] release_command` in [`fly.toml`](fly.toml): Fly boots a one-off machine from the new image, runs the migration, and only promotes the release if it exits 0. The `DATABASE_URL` secret must be present.

## Observability in production

* The API serves `/metrics` on the public app; the worker serves `/metrics` on port 9100 over the private network.
* Grafana dashboards are provisioned from `ops/grafana/dashboards/feedstream.json`.
* Structured JSON logs are written to stdout and aggregated by Fly's log shipper.

## Production overrides

The following defaults are flipped in production (`APP_ENV=production`):

* `ENABLE_DOCS=false` — `/docs`, `/redoc`, and `/openapi.json` return 404
* `ENABLE_METRICS=true` — `/metrics` is exposed and scraped by the external Prometheus
* `LOG_LEVEL=INFO`
* `RETENTION_DAYS=30`, `RETENTION_INTERVAL_MINUTES=1440`

---

# Local Development

Requires Python 3.11+ and Docker (Docker Desktop, which needs WSL2 on Windows). No cloud account needed - the whole stack runs locally.

## Clone Repository

```bash
git clone https://github.com/Archangel-77/feedstream.git
cd feedstream
```

## Start Infrastructure

```bash
docker compose up -d postgres redis
```

Add `prometheus grafana` to also run the observability stack (`http://localhost:9090` and `http://localhost:3000`, admin/admin). Prometheus scrapes `host.docker.internal:8000` and `:9100`, so start the API and worker before expecting panels to show data.

## Install Dependencies

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## Run Migrations

```bash
alembic upgrade head
```

## Start API

```bash
uvicorn feedstream.main:app --reload
```

## Start Worker

```bash
python -m feedstream.worker
```

It serves its own metrics on `WORKER_METRICS_PORT` (9100) and stops cleanly on `SIGINT`/`SIGTERM`. On Windows it falls back to `signal.signal`, since asyncio has no `add_signal_handler` there.

---

# Testing

Feedstream treats testing as a first-class feature. Every test file under `tests/` maps to a real production concern. 61 tests across 12 files, run on Python 3.11 and 3.13 in CI.

| Test file | Covers |
| --- | --- |
| `test_health.py` | `/healthz` liveness behavior |
| `test_events.py` | `/events` filtering, cursor pagination, validation, response schema |
| `test_cache.py` | Cache hits, misses, TTL, `SCAN`-based invalidation, and Redis-outage cooldown |
| `test_rate_limit.py` | slowapi limits on `ops` and `events` tags, storage URI derivation, fail-open when storage is unreachable |
| `test_metrics.py` | `/metrics` output and Prometheus client wiring |
| `test_tracing.py` | Request-ID propagation middleware |
| `test_worker.py` | Ingestion, dedup, retry, circuit breaker, failure backoff, signal handling, graceful shutdown |
| `test_worker_metrics.py` | Worker Prometheus endpoint serves `/metrics` and 404s other paths |
| `test_lifespan.py` | Embedded worker and retention tasks start, and stop cleanly, inside the API process |
| `test_retention.py` | Retention job deletes only expired rows, batch size honored |
| `test_debug_stats.py` | `/debug/stats` token auth and payload shape |
| `test_landing.py` | `/` landing page renders with correct links |

Fixtures in `tests/conftest.py` provide an isolated SQLite-backed test database, a fake Redis stub, and pre-seeded events — tests run with no external services required.

Run tests:

```bash
pytest
```

Run with coverage:

```bash
pytest --cov=feedstream --cov-report=term-missing
```

---

# CI/CD

Every push triggers automated validation via [`.github/workflows/ci.yml`](.github/workflows/ci.yml):

1. Ruff lint (`ruff check`)
2. Ruff format check (`ruff format --check`)
3. MyPy type checking
4. Pytest on Python 3.11 and 3.13

Deployment: when CI succeeds on `main`, [`.github/workflows/deploy-render.yml`](.github/workflows/deploy-render.yml) POSTs the Render deploy hook (stored as the `RENDER_DEPLOY_HOOK` secret), so a commit is only deployed after lint and tests pass. The Fly.io workflow ([`deploy.yml`](.github/workflows/deploy.yml)) stays manual and is only used for the paid profile.

---

# Architecture

End-to-end view of the system:

```mermaid
flowchart LR
    subgraph Upstream
        A[AIS WebSocket Stream]
    end

    subgraph Ingestion
        B[Worker Process]
        CB[Circuit Breaker]
        RT[Retry + Backoff]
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
    F[Client] --> E
```

**Data flow**

1. Worker consumes AIS events from the upstream WebSocket feed.
2. Worker normalizes the event and computes a deterministic `dedup_key`.
3. Worker writes to Postgres with `INSERT ... ON CONFLICT (dedup_key) DO NOTHING`.
4. Worker invalidates the affected Redis cache keys after successful writes.
5. API queries Postgres and returns cursor-paginated, filtered responses.
6. API caches hot query responses in Redis with a 5-minute TTL.
7. Prometheus scrapes `/metrics` from both API and worker; Grafana visualizes trends.

For the full component breakdown, reliability patterns, and trade-offs see:

* [ARCHITECTURE.md](ARCHITECTURE.md)
* Architecture Decision Records (ADRs):
  * [0001 — Prometheus + Grafana observability](docs/adr/0001-prometheus-grafana-observability.md)
  * [0002 — Backup strategy for production Postgres](docs/adr/0002-backup-strategy-for-production-postgres.md)
  * [0003 — Idempotent ingestion with `dedup_key`](docs/adr/0003-idempotent-ingestion-with-dedup-key.md)
  * [0004 — Redis cache with TTL and write invalidation](docs/adr/0004-redis-cache-with-ttl-and-write-invalidation.md)
  * [0005 — Retry backoff and circuit breaker](docs/adr/0005-retry-backoff-and-circuit-breaker-for-upstream-resilience.md)
  * [0006 — Free-tier single-process deployment](docs/adr/0006-free-tier-single-process-deployment.md)
* Blog write-up: [Three bugs that only appeared in production](docs/blog/devto-post.md) ([publishing checklist](docs/blog/publish.md))

---

# Design Decisions

Key architectural choices include:

| Decision                      | Reason                                |
| ----------------------------- | ------------------------------------- |
| Separate worker process       | Isolation between ingestion and API (embedded on the free single-service profile) |
| PostgreSQL as source of truth | Reliability and query capability      |
| Database-level `dedup_key`    | Idempotency survives restarts and replays, unlike in-memory sets |
| Redis caching                 | Reduced latency and database pressure, with a fail-fast outage policy |
| Cursor pagination             | Better scaling characteristics        |
| Prometheus + Grafana          | Industry-standard observability       |
| Structured logging            | Easier diagnostics and debugging      |
| Render (free) / Fly.io (paid) | Zero-cost public demo; multi-process profile when volume justifies it |

Detailed explanations are available in the ADR documents ([0001](docs/adr/0001-prometheus-grafana-observability.md)–[0006](docs/adr/0006-free-tier-single-process-deployment.md)).

---

# Known Limitations and Trade-offs

Decisions made in the interest of simplicity, with the cost acknowledged up front.

| Decision | Trade-off |
| --- | --- |
| **Single ingestion worker** | No consumer-group semantics. Horizontal scaling would require partitioning the upstream by MMSI range or migrating to a broker (Kafka, NATS). Easy to add later. |
| **Cache TTL of 5 minutes** | `/events` responses may be up to 5 minutes stale after a new write. Invalidation is best-effort; the TTL is the safety net. Acceptable because every response is anchored to a `received_at` timestamp the client can re-check. |
| **Cursor pagination** | More complex than offset pagination for both client and server. Chosen because offset performance degrades on large tables and produces unstable results under concurrent writes. |
| **Cursor format is base64-encoded `received_at:id`** | Tied to a single sort order. If the API ever supports sorting by other columns, the cursor must be redesigned (e.g. a JSON envelope). |
| **In-process circuit breaker** | State is per-process, so each Fly machine maintains its own breaker. Acceptable because the breaker is short-lived (default 60 s). For multi-replica correctness, move it to Redis. |
| **Postgres as the only durable store** | No read replica. If the query load grows, the API process and retention job will compete for the same primary connection pool. |
| **`ENABLE_DOCS` differs by profile** | The paid Fly profile hides `/docs`; the public Render demo serves it, because reviewers need to reach the schema. Gate it behind `DEBUG_STATS_TOKEN` if that matters. |
| **Free tier sleeps after 15 idle minutes** | Ingestion pauses while asleep and the next request waits ~60 s for a cold start. A keep-alive pinger would consume the entire 750 instance-hour monthly allowance, so none is configured. |
| **Free instance is 0.1 vCPU** | Throughput is well below the ~90 events/s observed on a local machine against the same upstream. Ingestion is bound by Postgres round-trips, not by the stream. |
| **Cache is not durable on the free profile** | Render's free Key Value is in-memory, so the cache empties on restart. Correctness does not depend on it: misses fall through to Postgres and the outage cooldown makes the failure cheap. |

---

# Roadmap

Ideas considered for a future iteration, ordered roughly by impact:

| Area | Idea | Notes |
| --- | --- | --- |
| Query | Geographic bounding-box filters (`?bbox=lat1,lon1,lat2,lon2`) | Natural fit for the AIS payload; needs a GIST index |
| Query | Time-bucketed aggregates (`/events/stats?bucket=1h`) | Reduces load on long time-range scans |
| Throughput | Multi-worker ingestion with a real broker (Kafka / NATS) | The single worker tops out around 90 events/s on one core against this upstream |
| Throughput | Read replica for the API process | Decouples query load from retention writes |
| Cache | Move circuit-breaker state into Redis | Required before scaling to more than one worker replica |
| Streaming | WebSocket or SSE push endpoint for new events | Complements the current poll-based `/events` |
| Analytics | Vessel movement aggregation and dwell-time analytics | Separate read model, can be backed by hourly rollups |
| Operations | Alerting rules in Grafana (e.g. ingestion flatline, error rate spike) | Closes the observability loop |
| Operations | Smoke test that opens the real upstream socket and asserts one message arrives | Would have caught the handshake-timeout bug before deploy |

---

# Portfolio Value

Feedstream was intentionally designed to demonstrate backend engineering competencies that extend beyond CRUD applications.

The project showcases:

* Distributed systems fundamentals
* Reliability engineering
* Observability practices
* Cloud deployment
* Operational thinking
* API design
* Data engineering concepts

It is designed to answer a common interview question:

> “Can this person build and operate a real service?”

Feedstream is the practical demonstration of that capability.

---

# License

MIT License

See [LICENSE.md](LICENSE.md) for details.
