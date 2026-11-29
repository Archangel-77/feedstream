# LinkedIn post — ready to publish

Attach `docs/images/grafana-dashboard.png` when you post (LinkedIn posts with an image get roughly 2× the reach of text-only).

---

## Primary post (copy the block below)

Every test passed. CI was green. And the service was silently ingesting nothing.

I built feedstream — a real-time service that ingests live AIS maritime data (ship positions broadcast over WebSocket), stores it idempotently in Postgres, and serves filtered queries through a cached API.

The code was fine. The bugs were all in the gap between "works on my machine" and "works when deployed."

Three that only showed up in production:

1. The worker could never connect.
The upstream WebSocket handshake takes 19-31 seconds. The library's default timeout is 10. Every connection attempt died before it started, and the retry logic only matched dropped connections — not timeouts. So it retried forever, logged cheerfully, and stored zero rows.

2. A dead cache throttled ingestion 120x.
When Redis was unreachable, every insert waited ~2 seconds on a cache invalidation that was doomed anyway. Ingestion crawled at 0.5 events/sec.
Fix: fail fast (1s socket timeout) and bypass the cache for a 30s cooldown instead of paying the timeout on every write.
Same 75-second test window: 28 events before, 3,436 after.

3. Rate limiting blocked the event loop.
The limiter's Redis client is synchronous. A slow cache call blocked every request: /healthz took 5-10 seconds.
Fix: bound the socket, and use in-process counters on a single instance. /healthz went to 96ms.

The part I'm actually proud of, though, is the boring one: database-level dedup.

AIS feeds replay events constantly. Instead of handling duplicates in application code, each event gets a deterministic dedup_key (MMSI + message type + timestamp), enforced unique in Postgres, inserted with ON CONFLICT DO NOTHING.

115,000+ events ingested from the live feed. Zero duplicate rows. Not because the code is careful — because the database doesn't allow otherwise.

Stack: Python, FastAPI, PostgreSQL, Redis, Prometheus, Grafana, Docker, Alembic, GitHub Actions.
61 tests, lint and type checks gate every push, and deploys only run after CI passes.

It's running on a free tier, so it sleeps when idle — the first request after a quiet spell takes about a minute to wake. Everything else is real: live data, real migrations, real metrics.

Live: https://feedstream-wnoj.onrender.com
Code: https://github.com/Archangel-77/feedstream

Happy to go deeper on any of the three failures if it's useful — the first one especially, because no amount of unit testing catches a timeout you don't know exists.

#python #backend #fastapi #postgresql #redis #observability #sre #devops

---

## Short version (~700 chars, for a repost or a comment)

I deployed a real-time ingestion service this week. CI was green. It ingested nothing.

The upstream WebSocket handshake takes 19-31s. The default timeout was 10s. Every connection attempt timed out, and the retry logic didn't count timeouts as failures — so it looped silently.

Two more bugs only appeared under real conditions: an unreachable cache throttled ingestion 120x, and the rate limiter's synchronous Redis client blocked the event loop, making health checks take 5-10 seconds.

Fixed all three, then verified with 115k live events and zero duplicates.

Live: https://feedstream-wnoj.onrender.com
Code: https://github.com/Archangel-77/feedstream

#python #backend #fastapi #observability

---

## First comment (post this yourself, right after publishing)

The dedup detail, since it's the part that survives scale:

I don't check for duplicates in code. Each event gets a deterministic key (MMSI + message type + timestamp), Postgres enforces uniqueness on it, and inserts use ON CONFLICT DO NOTHING.

Restarts, replays, and network retries all converge on the same row. The insert returns "duplicate" and the worker moves on — no read-before-write, no race between two workers.

It also made the metrics honest: "inserted" vs "duplicate" is a real counter, so I can see replay behaviour in Prometheus instead of guessing.

---

## Posting notes

- **Image:** attach `docs/images/grafana-dashboard.png` (the six-panel Grafana dashboard). Alt text: "Feedstream Grafana dashboard: ingestion rate, ingestion and query p95 latency, worker state, cache hit ratio, DB pool usage."
- **First two lines matter most** — only ~200 characters show before "see more". The hook is deliberately the failure, not the success.
- **Links:** keep them on their own lines at the end.
- **Best time:** Tuesday-Thursday, 08:00-10:00 in your audience's timezone.
- **Engagement:** reply to every comment in the first 90 minutes; that window drives distribution more than the post itself.

---

## Claims check (all measured this week, nothing rounded up)

| Claim | Evidence |
| --- | --- |
| Handshake 19-31s | Three timed connections: 29.9s, 19.0s, 31.0s |
| Default timeout 10s | `websockets.connect` `open_timeout` default |
| 28 → 3,436 events, same window | 75-second worker run before/after the cache cooldown fix |
| ~120x | 3,436 / 28 ≈ 123 |
| /healthz 5-10s → 96ms | Render logs before the fix; measured after |
| 115,000+ events, zero duplicates | `count(*) = count(distinct dedup_key)` on Neon |
| 61 tests | `pytest` |
