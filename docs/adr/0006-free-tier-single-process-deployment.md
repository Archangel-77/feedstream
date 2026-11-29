# ADR-0006: Free-tier single-process deployment profile

## Status
Accepted

## Context
The project needs a publicly reachable instance so reviewers can hit `/docs` and `/events` without cloning anything. Fly.io has no free tier and requires a payment method, so the earlier Fly-only plan left the service permanently undeployed while the README claimed a live URL.

Constraints for any replacement:
- Zero recurring cost and no credit card.
- The stack needs Postgres, Redis, a long-lived WebSocket consumer, and a periodic retention job.
- The API must stay responsive while ingestion is running.

Free platform offerings are narrow: Render's free *web service* is one process and spins down after 15 minutes idle; its free *Postgres* expires after 30 days; its free *Key Value* instance is in-memory only. Neon's free Postgres is permanent and does not expire.

## Decision
Run a **single free Render web service** (Docker, from `render.yaml`) with:
- Postgres on **Neon** (permanent free tier) rather than Render Postgres (30-day expiry).
- Redis on **Render Key Value** (free, in-memory, acceptable for a cache).
- The ingestion worker and retention job **embedded in the API process**, gated by `ENABLE_EMBEDDED_WORKER` / `ENABLE_EMBEDDED_RETENTION`, because free plans allow one service.

`fly.toml` remains as the paid profile with separate processes for anyone who wants it.

Two behaviours had to become Redis-independent for this to be safe:
- Cache reads/writes/invalidation fail fast (1s socket timeout) and bypass Redis for a 30s cooldown.
- Rate limiting falls back to per-process counters and fails open, instead of returning 500s when storage is unreachable.

## Alternatives Considered
- **Keep Fly.io only**: correct at runtime, but undeployable at zero cost, and it is what produced the false "live" claims.
- **Render free Postgres**: expires after 30 days, taking the demo's data with it.
- **Render free background worker**: not offered; background workers are paid.
- **Always-free VM (Oracle Cloud ARM / GCP e2-micro)**: genuinely always-on and would keep the three-process layout, but both require a card for identity verification and have capacity/quota friction. Documented as an upgrade path.
- **Hugging Face Spaces**: free and card-less, but geared to a single port and long sleep windows; less representative of a backend deployment.
- **GitHub Actions cron as the worker**: free but scheduled runs are best-effort and delayed, which would misrepresent ingestion reliability.

## Consequences
- **Pros**: deployable at $0 with no card; the deployed topology still exercises the real ingestion, dedup, caching, and retention code; data persists in Neon across restarts and spin-downs.
- **Cons**: the free service sleeps after 15 minutes idle (about a minute to wake), so ingestion is intermittent rather than 24/7; the worker shares CPU with the API; Key Value is lost on restart (cache only); retention is shortened to 7 days to stay inside the free storage budget.
- **Monitoring**: no keep-alive pinger is configured, since 24/7 uptime would consume the entire 750 instance-hour monthly allowance and generate continuous egress.

## Follow-ups
- Re-evaluate the always-free VM path if continuous ingestion becomes a requirement.
- If uptime matters more than cost, flip to `fly.toml` and set `ENABLE_EMBEDDED_*` back to `false`.
