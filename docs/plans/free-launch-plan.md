# Free launch plan

**Status: executed on 2026-11-29.** Live at <https://feedstream-wnoj.onrender.com> (Render free web service, Neon Postgres, Frankfurt). Phases 1-4 below are complete; phase 5 is optional.

Goal: a public, $0, no-card instance that a reviewer can open, query, and read the docs from - without changing the architecture claims in the repo.

- **Owner of phases 1-2:** repository owner (account creation cannot be delegated).
- **Owner of phases 3-5:** either side; phase 3 is verification I can run once the URL exists.
- **Definition of done:** `/healthz` returns 200, `/docs` renders, `/events` returns non-empty data, `feedstream_events_ingested_total` is non-zero, and every "live" link in the repo points at the real deployment.

Current state: repository work is complete and CI-green. Nothing is deployed. `render.yaml` and `fly.toml` both describe a working topology; only accounts and credentials are missing.

---

## Phase 0 - Repository readiness (done)

- [x] Single-process mode: `ENABLE_EMBEDDED_WORKER` / `ENABLE_EMBEDDED_RETENTION` start the ingest loop and purge job inside the API lifespan.
- [x] Container honours `$PORT` and applies migrations before binding it (`RUN_MIGRATIONS_ON_START`), since Render free has no pre-deploy hook.
- [x] Image ships `alembic.ini` + `alembic/`; without them no platform could migrate the database.
- [x] Redis is optional at runtime: cache fails fast and cools down, rate limits fall back to process memory instead of 500ing.
- [x] `render.yaml` blueprint: free web service, free Key Value, Neon for Postgres.
- [x] Verified locally: 4,510 events ingested through the real lifespan with the API serving concurrently, all dedup keys distinct.

---

## Phase 1 - Database (Neon, ~3 min)

1. Sign up at <https://neon.com> (GitHub login works; **no card**).
2. Create a project in the region closest to where you will host (e.g. `aws-eu-central-1` for Frankfurt).
3. Open **Connection string** and copy the **direct** (non-pooled) URL. The pooled URL uses PgBouncer, which is incompatible with asyncpg's prepared statements unless the client is reconfigured.
4. Rewrite it for SQLAlchemy's async driver:

   ```
   postgresql+asyncpg://USER:PASSWORD@ep-xxxx.REGION.aws.neon.tech/neondb?ssl=require
   ```

   - `postgresql://` -> `postgresql+asyncpg://`
   - `sslmode=require` -> `ssl=require` (asyncpg parameter name)
   - percent-encode special characters: `@` -> `%40`, `%` -> `%25`

**Acceptance:** the URL starts with `postgresql+asyncpg://` and ends with `?ssl=require`.

**Failure modes**
| Symptom | Cause |
| --- | --- |
| `invalid DSN` / connection refused | wrong scheme, still `postgresql://` |
| `password authentication failed` | password contains `@` or `%` and was not encoded |
| `prepared statement ... does not exist` | you used the pooled endpoint |

---

## Phase 2 - Host (Render Blueprint, ~8 min)

1. Sign up at <https://render.com> with GitHub (**no card**; stop if it asks for one).
2. **New +** -> **Blueprint** -> connect `Archangel-77/feedstream`, branch `main`.
3. Render parses `render.yaml` and prompts for the `sync: false` values:
   - `DATABASE_URL` -> the Neon URL from phase 1
   - `AIS_API_KEY` -> the key in the local `.env`
   It generates `DEBUG_STATS_TOKEN` and wires `REDIS_URL` to a new free Key Value instance.
4. **Apply**. First build is 3-6 minutes (Docker build + `pip install`).
5. Read the assigned URL from the dashboard. Render appends a random suffix if the name is taken.

**Acceptance:** the service shows *Live*, and `PUBLIC_BASE_URL` in `render.yaml` matches the real hostname (commit the change if it does not).

**Failure modes**
| Symptom | Cause |
| --- | --- |
| Deploy fails at build | Dockerfile/COPY path error - check the failing step in the build log |
| Container exits immediately | `alembic upgrade head` failed; the log shows the DSN or connection error |
| Live but 502 | app bound to the wrong port; confirm `$PORT` is used (it is by default) |
| Live but `/events` 500 | migrations skipped (`RUN_MIGRATIONS_ON_START` not `true`) |

---

## Phase 3 - Validation (~10 min, includes cold start)

```bash
HOST=https://<service>.onrender.com
curl -sS -o /dev/null -w 'healthz %{http_code}\n' "$HOST/healthz"      # first call wakes the service (~60s)
curl -sS -o /dev/null -w 'docs    %{http_code}\n' "$HOST/docs"
curl -sS "$HOST/events?limit=1" | jq '.total_count'                     # rows ingested so far
curl -sS "$HOST/metrics" | grep '^feedstream_events_ingested_total'
curl -sS -H "X-Debug-Token: <generated token>" "$HOST/debug/stats"
```

Expected: `healthz 200`, `docs 200`, a non-zero `total_count` within ~60s of the wake (the AIS handshake alone takes 20-30s), and `status="inserted"` counters above zero.

**Things to watch**
- **Throughput on 0.1 vCPU + Neon latency.** The local run did ~76 events/s; the free instance will be slower, bounded by insert round-trips. If the counters barely move, the mitigation is to ingest fewer message types or sample the stream before writing - a small worker change, not an architecture change.
- **Cold start.** ~60s to wake, then the handshake. Reviewers may hit an empty `/events` on the very first request; a second request a minute later must return data.
- **Dedup.** `count(*) = count(distinct dedup_key)` via `/debug/stats` or a Neon SQL editor query.

---

## Phase 4 - Make the repo truthful again (~5 min, I can do)

- [x] `README.md` -> "Deployment status": live URL, `/docs`, `/healthz`, `/metrics`.
- [x] `render.yaml` -> `PUBLIC_BASE_URL` set to the assigned subdomain (`feedstream-wnoj`).
- [x] `docs/career/cv-bullets.md`, `feedback-request.md`, `github-profile-readme.md`, `linkedin-post.md` -> live URL restored.
- [x] `docs/career/week6-rollout-checklist.md` -> hosted-instance items ticked.
- [x] GitHub repo homepage set to the live URL.
- [x] `todo.md` -> completed items moved to "Done".

---

## Phase 5 - Evidence and promotion (optional, no blockers)

- [ ] Capture the Grafana dashboard during a live local run (Docker Compose), crop to the panels, save under `docs/images/`, reference from the README.
- [ ] Publish `docs/blog/circuit-breaker-dedup-lessons.md` to Dev.to/Medium and link it from the README.
- [ ] Pin the repo on the GitHub profile; add it to CV and LinkedIn Featured.
- [ ] One external developer review; fold the findings back into `todo.md`.

---

## Cost and safety guardrails

- No card on either account; if a provider asks for payment details before the free resource is created, stop and tell me.
- No keep-alive pinger: 24/7 uptime would consume the full 750 monthly instance-hours and generate continuous egress to Neon.
- Delete the Render service at any time to stop everything; Neon data survives independently.
- Secrets live only in the Render dashboard and the local `.env`; none are committed.

## Rollback

1. Render dashboard -> service -> *Suspend* (instant) or *Delete*.
2. Neon: keep the project (data persists) or delete it; the app simply cannot connect afterwards.
3. `fly.toml` remains untouched, so the paid topology is always available if free limits become a problem.
