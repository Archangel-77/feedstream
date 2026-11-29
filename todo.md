# feedstream — remaining work

Last updated 2026-11-29. The repository-side issues from the initial audit are resolved; what remains is external (requires Fly.io credentials, publishing accounts, or manual capture).

Verified after the changes: `pytest` → 47 passed (80% coverage), `ruff check .` clean, `ruff format --check .` clean, `mypy src/` clean; CI on `main` is green for lint and both test legs (3.11, 3.13).

---

## Done

### Deployment configuration

- [x] [`fly.toml`](fly.toml) now defines the missing `worker` process, `WORKER_METRICS_PORT`, `kill_signal`/`kill_timeout`, and a `[deploy] release_command = "alembic upgrade head"`, so migrations run on every release.
- [x] [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml) is manual-only, has a `concurrency` group, and fails with an actionable message when `FLY_API_TOKEN` is missing.
- [x] Worker metrics are documented as private-network only (`feedstream.internal:9100`) instead of an assumed public scrape.

### CI / tooling reproducibility

- [x] CI split into `lint` (3.13) and `test` (matrix 3.11 + 3.13); the Python 3.10 EOL runtime is no longer tested.
- [x] [Dockerfile](Dockerfile) base image aligned to `python:3.13-slim`.
- [x] Direct dependencies in [pyproject.toml](pyproject.toml) carry major-version upper bounds; `requires-python` raised to `>=3.11`.
- [x] [.pre-commit-config.yaml](.pre-commit-config.yaml) uses local `ruff`/`mypy` hooks from the dev environment, removing the version drift against CI.
- [x] `asyncio_default_fixture_loop_scope` set; `pytest-cov` added so the documented coverage command works.

### Code

- [x] Timezone-aware timestamps (`datetime.now(UTC)`) in [`main.py`](src/feedstream/main.py) and [`retention.py`](src/feedstream/retention.py); tests use naive UTC explicitly for SQLite.
- [x] `RedisClient.delete_pattern` uses `SCAN` instead of blocking `KEYS`, with a regression test in [`tests/test_cache.py`](tests/test_cache.py).

### Documentation

- [x] README: removed the dead uptime badge, replaced "Live Environment" with an accurate "Deployment status", fixed the Week 5/6 status rows, corrected the `LICENSE` link, added `test_worker_metrics.py` to the testing table, and rewrote the Deployment/CI sections.
- [x] [`ARCHITECTURE.md`](ARCHITECTURE.md) and [ADR 0005](docs/adr/0005-retry-backoff-and-circuit-breaker-for-upstream-resilience.md) now describe the circuit breaker's real scope (connection establishment) and the actual shutdown behaviour.
- [x] Removed the unusable placeholder screenshots (`docs/images/grafana-dashboard.png` showed "No data"; `swagger-ui.png` was an error page) and updated [`docs/week6-finalization.md`](docs/week6-finalization.md).
- [x] Career drafts no longer claim a live deployment; test counts corrected to 47/11.

---

## Remaining (external or credential-dependent)

- [ ] **Provision the Fly app and dependencies.** Follow README → Deployment → First-time setup: `fly apps create feedstream`, attach Postgres, set `REDIS_URL` / `AIS_API_KEY` / `DEBUG_STATS_TOKEN`.
- [ ] **Add the `FLY_API_TOKEN` repository secret** (`gh secret set FLY_API_TOKEN`). The repo currently has no Actions secrets, which is why every historical deploy failed at the Fly step.
- [ ] **Run one successful deploy** (`gh workflow run deploy.yml`) and confirm `/healthz` returns 200 plus non-zero `feedstream_events_ingested_total`.
- [ ] **Re-enable auto-deploy** by restoring the `push: branches: ["main"]` trigger in [`deploy.yml`](.github/workflows/deploy.yml).
- [ ] **Restore the live links** (README status section, uptime badge, career drafts) and set the GitHub repo homepage URL once the deployment is up.
- [ ] **Capture a real Grafana screenshot** during a live run, cropped to the dashboard (no browser chrome), and reference it from the README.
- [ ] **Publish the blog post** ([`docs/blog/circuit-breaker-dedup-lessons.md`](docs/blog/circuit-breaker-dedup-lessons.md)) and link it from the README.
- [ ] **Promote the project**: pin it on the GitHub profile, add it to CV and LinkedIn Featured.
- [ ] **Get one developer feedback pass** and apply the edits.
