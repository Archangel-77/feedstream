# feedstream — remaining work

Last updated 2026-11-29. The repository-side issues from the initial audit are resolved; what remains is external (requires Fly.io credentials, publishing accounts, or manual capture).

Verified after the changes: `pytest` → 51 passed, `ruff check .` clean, `ruff format --check .` clean, `mypy src/` clean.

---

## Done

### Deployment configuration

- [x] [`fly.toml`](fly.toml) now defines the missing `worker` process, `WORKER_METRICS_PORT`, `kill_signal`/`kill_timeout`, and a `[deploy] release_command = "alembic upgrade head"`, so migrations run on every release.
- [x] [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml) is manual-only, has a `concurrency` group, and fails with an actionable message when `FLY_API_TOKEN` is missing.
- [x] Worker metrics are documented as private-network only (`feedstream.internal:9100`) instead of an assumed public scrape.
- [x] **Free deployment path**: [`render.yaml`](render.yaml) deploys the API, worker, and retention job as one Render free web service against Neon free Postgres, with [`ADR 0006`](docs/adr/0006-free-tier-single-process-deployment.md) recording the trade-offs. `ENABLE_EMBEDDED_WORKER` / `ENABLE_EMBEDDED_RETENTION` drive single-process mode; the container honours `$PORT`.

### CI / tooling reproducibility

- [x] CI split into `lint` (3.13) and `test` (matrix 3.11 + 3.13); the Python 3.10 EOL runtime is no longer tested.
- [x] [Dockerfile](Dockerfile) base image aligned to `python:3.13-slim`.
- [x] Direct dependencies in [pyproject.toml](pyproject.toml) carry major-version upper bounds; `requires-python` raised to `>=3.11`.
- [x] [.pre-commit-config.yaml](.pre-commit-config.yaml) uses local `ruff`/`mypy` hooks from the dev environment, removing the version drift against CI.
- [x] `asyncio_default_fixture_loop_scope` set; `pytest-cov` added so the documented coverage command works.

### Code

- [x] Timezone-aware timestamps (`datetime.now(UTC)`) in [`main.py`](src/feedstream/main.py) and [`retention.py`](src/feedstream/retention.py); tests use naive UTC explicitly for SQLite.
- [x] `RedisClient.delete_pattern` uses `SCAN` instead of blocking `KEYS`, with a regression test in [`tests/test_cache.py`](tests/test_cache.py).
- [x] **Worker could never connect to the AIS stream.** Live testing showed the upstream WebSocket handshake takes 19-31s, but `websockets.connect` defaults to a 10s `open_timeout`. The worker now passes `AIS_OPEN_TIMEOUT_SECONDS` (default 60), retries handshake timeouts with backoff, and routes the awaited handshake through `CircuitBreaker.acall` so real failures count.
- [x] **Redis outage throttled ingestion ~150x.** Each insert awaited a doomed cache invalidation (~2s when Redis was unreachable). Added 1s connect/command timeouts plus a 30s failure cooldown that bypasses the cache entirely.

### Live verification (2026-11-29, real upstream)

- AIS API key valid: `SubscriptionConfirmation` received, real `PositionReport`/`StaticDataReport` events flowing.
- Stream stable: 5,596 messages in 60s with the connection staying open.
- End-to-end worker run against SQLite with Redis deliberately unavailable: **3,436 events stored in ~45s, 0 duplicate `dedup_key`s** (was 28 rows before the cooldown fix).

### Documentation

- [x] README: removed the dead uptime badge, replaced "Live Environment" with an accurate "Deployment status", fixed the Week 5/6 status rows, corrected the `LICENSE` link, added `test_worker_metrics.py` to the testing table, and rewrote the Deployment/CI sections.
- [x] [`ARCHITECTURE.md`](ARCHITECTURE.md) and [ADR 0005](docs/adr/0005-retry-backoff-and-circuit-breaker-for-upstream-resilience.md) now describe the circuit breaker's real scope (connection establishment) and the actual shutdown behaviour.
- [x] Removed the unusable placeholder screenshots (`docs/images/grafana-dashboard.png` showed "No data"; `swagger-ui.png` was an error page) and updated [`docs/week6-finalization.md`](docs/week6-finalization.md).
- [x] Career drafts no longer claim a live deployment; test counts corrected to 47/11.

---

## Remaining (external or credential-dependent)

- [ ] **Deploy the free profile.** Create a Neon project, then a Render Blueprint from this repo; paste `DATABASE_URL` and `AIS_API_KEY` when prompted. No card is required for either. Update `PUBLIC_BASE_URL` in [`render.yaml`](render.yaml) if Render assigns a suffixed subdomain.
- [ ] **Confirm the deployed instance**: `/healthz` returns 200 after the ~1 minute cold start, `/events?limit=1` returns rows, and `/metrics` shows non-zero `feedstream_events_ingested_total` once the worker finishes its handshake.
- [ ] **Optional, paid alternative**: provision Fly per README -> Deployment -> First-time setup and set `FLY_API_TOKEN`; the repo currently has no Actions secrets, which is why every historical Fly deploy failed.
- [ ] **Restore the live links** (README status section, career drafts) and set the GitHub repo homepage URL once the deployment is up.
- [ ] **Capture a real Grafana screenshot** during a live run, cropped to the dashboard (no browser chrome), and reference it from the README.
- [ ] **Publish the blog post** ([`docs/blog/circuit-breaker-dedup-lessons.md`](docs/blog/circuit-breaker-dedup-lessons.md)) and link it from the README.
- [ ] **Promote the project**: pin it on the GitHub profile, add it to CV and LinkedIn Featured.
- [ ] **Get one developer feedback pass** and apply the edits.
