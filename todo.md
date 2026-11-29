# feedstream — remaining work

Last updated 2026-11-29.

**Status:** all in-repo work is complete — 55 tests, `ruff check`, `ruff format --check`, `mypy src/` and CI (lint + 3.11 + 3.13) are green on `main`. The project is **not deployed**; the only blocker is provisioning two free accounts.

**Execution plan:** [docs/plans/free-launch-plan.md](docs/plans/free-launch-plan.md) — phases, commands, expected outputs, failure triage, rollback.

---

## P0 — Blocking (needs your accounts, ~15 min, no card)

- [ ] **1. Create the database — Neon** (<https://neon.com>)
  - Create a project in the region closest to the host (e.g. `aws-eu-central-1` for Frankfurt).
  - Copy the **direct** (non-pooled) connection string, then rewrite it:
    `postgresql+asyncpg://USER:PASSWORD@ep-xxxx.REGION.aws.neon.tech/neondb?ssl=require`
  - Encode special characters (`@` -> `%40`, `%` -> `%25`).
  - *Accept:* URL starts with `postgresql+asyncpg://` and ends with `?ssl=require`.

- [ ] **2. Create the service — Render Blueprint** (<https://render.com>)
  - **New +** -> **Blueprint** -> connect `Archangel-77/feedstream` (branch `main`).
  - Paste `DATABASE_URL` (step 1) and `AIS_API_KEY` (local `.env`) when prompted; `DEBUG_STATS_TOKEN` and `REDIS_URL` are generated/wired automatically.
  - *Accept:* service shows *Live* and the assigned hostname is known.

- [ ] **3. Send me the deployed URL** (and note if Render appended a suffix to `feedstream`).

## P1 — Immediately after deploy (I can run these, ~10 min)

- [ ] **4. Verify the live instance** — `/healthz` 200 after the ~60s cold start, `/docs` 200, `/events?limit=1` returns rows within ~60s of waking, `/metrics` shows non-zero `feedstream_events_ingested_total`, dedup count equals distinct `dedup_key` count.
- [ ] **5. Align config** — `PUBLIC_BASE_URL` in [`render.yaml`](render.yaml) if the subdomain was suffixed.
- [ ] **6. Restore the live claims** — [README.md](README.md) "Deployment status", `docs/career/*.md` (4 files), `docs/career/week6-rollout-checklist.md`, and the GitHub repo homepage (`gh repo edit --homepage`).

## P2 — Optional, no blockers

- [ ] Capture a real Grafana screenshot during a live local run (cropped to the panels) and reference it from the README.
- [ ] Publish [`docs/blog/circuit-breaker-dedup-lessons.md`](docs/blog/circuit-breaker-dedup-lessons.md) and link it from the README.
- [ ] Pin the repo on the GitHub profile; add it to CV and LinkedIn Featured.
- [ ] Get one external developer review and fold the findings back here.
- [ ] Paid alternative (not required): provision Fly per README -> "First-time setup", set `FLY_API_TOKEN`, restore the `push` trigger in [`deploy.yml`](.github/workflows/deploy.yml).

---

## Done

### Deployment

- [x] [`fly.toml`](fly.toml): added the missing `worker` process, `WORKER_METRICS_PORT`, `kill_signal`/`kill_timeout`, and `[deploy] release_command = "alembic upgrade head"`.
- [x] [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml): manual-only, concurrency guard, fails loudly when `FLY_API_TOKEN` is unset.
- [x] [`render.yaml`](render.yaml): zero-cost profile — one free web service running API + worker + retention, free Key Value, Neon for Postgres ([ADR 0006](docs/adr/0006-free-tier-single-process-deployment.md)).
- [x] [Dockerfile](Dockerfile): honours `$PORT`, ships `alembic.ini` + `alembic/` (previously absent, so no deploy could migrate), and applies migrations when `RUN_MIGRATIONS_ON_START=true`.

### Code

- [x] Timezone-aware timestamps (`datetime.now(UTC)`); tests keep explicit naive UTC for SQLite.
- [x] `RedisClient.delete_pattern` uses `SCAN` instead of blocking `KEYS` (regression test included).
- [x] **Worker could never connect**: upstream handshake takes 19-31s vs the 10s `websockets` default. Now `AIS_OPEN_TIMEOUT_SECONDS` (default 60), handshake timeouts retried with backoff, and `CircuitBreaker.acall` counts real failures.
- [x] **Redis outage throttled ingestion ~150x**: 1s socket timeouts + 30s failure cooldown; measured 28 -> 3,436 rows in the same window.
- [x] **Redis outage 500'd every request**: rate limits fall back to in-process counters and fail open.
- [x] Embedded worker/retention mode driven by the FastAPI lifespan (`ENABLE_EMBEDDED_*`), with `SubscriptionConfirmation` control messages no longer logged as rejected events.

### CI / tooling

- [x] CI split into `lint` (3.13) and `test` (3.11 + 3.13); Python 3.10 EOL runtime dropped; actions moved to Node 24 releases.
- [x] Dependencies carry major-version upper bounds; `requires-python >=3.11`; Docker base aligned to `python:3.13-slim`.
- [x] Pre-commit uses local `ruff`/`mypy` hooks (no version drift); `pytest-cov` added; pytest-asyncio loop scope set.

### Documentation

- [x] README rewritten where it was false: no dead uptime badge, honest "Deployment status", correct Week 5/6 rows, working `LICENSE.md` link, complete testing table, rewritten Deployment/CI sections, free-tier path documented.
- [x] [ARCHITECTURE.md](ARCHITECTURE.md) + ADRs 0004/0005/0006 reflect real breaker scope, shutdown semantics, cache-outage policy, and deployment profiles.
- [x] Removed unusable screenshots (a "No data" Grafana capture and an error-page Swagger shot); career drafts no longer claim a live deployment.

---

## Known limitations (by design, not defects)

| Limitation | Consequence |
| --- | --- |
| Free instance sleeps after 15 min idle | ~60s cold start; ingestion only while warm |
| 0.1 vCPU + Postgres round-trips on free tier | Throughput well below the ~76 events/s measured locally |
| `RETENTION_DAYS=7` in `render.yaml` | Shorter history than the local default of 30 |
| Free Key Value is in-memory | Cache lost on restart (it is only a cache) |
| No keep-alive pinger | Deliberate: 24/7 would consume all 750 monthly instance-hours |
| Coverage ~80% | Thin spots: `retention_loop`, worker signal path, embedded mode against hosted Postgres |

## Verification snapshot

```
pytest                    55 passed
ruff check .              All checks passed
ruff format --check .     54 files already formatted
mypy src/                 Success: no issues found in 15 source files
GitHub Actions CI         success (lint, test 3.11, test 3.13)
```
