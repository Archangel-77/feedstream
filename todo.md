# feedstream — remaining work

Last updated 2026-11-29.

**Live:** <https://feedstream-wnoj.onrender.com> · [docs](https://feedstream-wnoj.onrender.com/docs) · [health](https://feedstream-wnoj.onrender.com/healthz) · [metrics](https://feedstream-wnoj.onrender.com/metrics)

**Status:** deployed and ingesting on Render's free tier (API + worker + retention in one process) with Postgres on Neon (Frankfurt). 60 tests, `ruff`, `mypy` and CI are green. Only optional, non-code work remains.

**Execution plan:** [docs/plans/free-launch-plan.md](docs/plans/free-launch-plan.md)

---

## Remaining (optional — no blockers)

- [ ] **Remaining:** capture a real Grafana screenshot during a live local run (Docker Compose), crop to the panels, add under `docs/images/`, reference from the README.
- [ ] Publish [`docs/blog/circuit-breaker-dedup-lessons.md`](docs/blog/circuit-breaker-dedup-lessons.md) to Dev.to/Medium and link it from the README.
- [ ] Pin the repo on the GitHub profile; add it to CV and LinkedIn Featured.
- [ ] Get one external developer review and fold the findings back here.

---

## Done

### Live deployment (2026-11-29)

- [x] Neon project `feedstream` (AWS eu-central-1, PostgreSQL 18.7), direct non-pooled endpoint, all 4 Alembic migrations applied.
- [x] Render Blueprint [`render.yaml`](render.yaml): free Docker web service + free Key Value, `DATABASE_URL`/`AIS_API_KEY` as prompted secrets, `DEBUG_STATS_TOKEN` generated.
- [x] Verified live: `/healthz` 200 (~96ms warm), `/docs` 200, `/events` returns live AIS rows, `/metrics` shows `worker_state{state="connected"} 1` and non-zero ingestion counters, **6,972 rows with 0 duplicate `dedup_key`s**, ~59 events/s.
- [x] GitHub repo description/topics set and homepage pointed at the live URL.
- [x] **Secrets rotated**: Neon role password reset and applied to Render; AIS key rotated to a new key with the two superseded keys disabled.
- [x] **Auto-deploy**: `.github/workflows/deploy-render.yml` POSTs Render's deploy hook only after CI succeeds (`RENDER_DEPLOY_HOOK` secret).
- [x] Measured live: `healthz` ~96 ms warm, ~59-75 events/s, dedup verified with zero duplicates.

### Fixed because the first deploy exposed them

- [x] **Rate limiting blocked the event loop.** `limits` uses a synchronous Redis client, so `/healthz` and `/events` took 5-10s. Socket timeouts are now 1s and `RATE_LIMIT_STORAGE_URI=memory://` is used on the single-instance free profile.
- [x] **Worker hammered a throttled upstream.** Retrying every 10s kept aisstream answering `HTTP 429`. `ingest_loop` now backs off exponentially (10s → 300s), resets after a successful connection, and wakes immediately on shutdown.
- [x] **Image could not migrate.** `alembic.ini`/`alembic/` were never copied into the image; both are now included and `RUN_MIGRATIONS_ON_START` applies them before binding `$PORT` (Render has no pre-deploy hook).
- [x] Render Blueprint validation: dropped `maxShutdownDelaySeconds` (unsupported on free) and added the required Key Value `ipAllowList`.

### Ingestion correctness

- [x] Upstream handshake takes 19-31s vs the 10s `websockets` default → `AIS_OPEN_TIMEOUT_SECONDS` (60), handshake timeouts retried, `CircuitBreaker.acall` counts real failures.
- [x] Redis outage throttled ingestion ~150x → 1s socket timeouts + 30s failure cooldown (measured 28 → 3,436 rows in the same window).
- [x] Timezone-aware timestamps; `SCAN` instead of `KEYS`; cached `SubscriptionConfirmation` control messages no longer logged as rejected events.

### CI / tooling

- [x] CI split into `lint` (3.13) and `test` (3.11 + 3.13); Python 3.10 dropped; actions on Node 24 releases.
- [x] Major-version upper bounds on dependencies; `requires-python >=3.11`; Docker base `python:3.13-slim`; local pre-commit hooks (no version drift).

### Documentation

- [x] README: honest deployment state, correct links, full testing table, free-tier and paid-tier deployment paths, measured numbers from the live run.
- [x] [ARCHITECTURE.md](ARCHITECTURE.md) + ADRs 0004/0005/0006 reflect breaker scope, shutdown semantics, cache-outage policy, and the single-process deployment profile.
- [x] Career drafts and the Week 6 checklist restored to the live URL; unusable screenshots removed.

---

## Known limitations (by design)

| Limitation | Consequence |
| --- | --- |
| Free instance sleeps after 15 min idle | ~1 min cold start; ingestion runs while warm |
| 0.1 vCPU + Neon round-trips | ~59 events/s observed, well below the ~76/s measured locally |
| `RETENTION_DAYS=7` | Shorter history than the local default of 30 |
| Free Key Value is in-memory | Cache lost on restart (cache only) |
| No keep-alive pinger | Deliberate: 24/7 would consume all 750 monthly instance-hours |
| Blueprint needs manual sync for config changes | App code auto-deploys via the Render deploy hook after CI; env/blueprint changes still need "Manual sync" |
| Coverage ~80% | Thin spots: `retention_loop`, worker signal path |

## Verification snapshot

```
pytest                    60 passed
ruff check .              All checks passed
ruff format --check .     54 files already formatted
mypy src/                 Success: no issues found in 15 source files
Live                      healthz 200 · docs 200 · events 200 · ingest connected
```
