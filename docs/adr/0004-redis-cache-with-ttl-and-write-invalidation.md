# ADR-0004: Redis Cache with TTL and Write Invalidation

## Status
Accepted

## Context
`/events` is a hot read path with repeated query shapes (latest events, common filters). Direct DB reads for all requests increase latency and database load.

## Decision
Use Redis query-result caching for selected read endpoints.

- Cache key includes filters, sort, and cursor parameters.
- Set TTL to keep data fresh while reducing repeated DB reads.
- Invalidate event-related keys on successful new writes.

## Alternatives Considered
- No cache: simplest but higher DB load and slower p95 under burst traffic.
- Very long TTL only: lower load but stale data risk.
- Materialized views only: useful for aggregates, not enough for dynamic filtered queries.

## Consequences
- Pros: lower median/p95 latency, better resilience to read bursts.
- Cons: invalidation complexity and occasional stale reads within TTL window.

## Redis outage policy

The cache must never take the service down. Connections and commands time out after `REDIS_SOCKET_TIMEOUT_SECONDS` (default 1s), and after one failure the client bypasses Redis for `REDIS_FAILURE_COOLDOWN_SECONDS` (default 30s), reading and writing straight to Postgres. Invalidation uses `SCAN`, not `KEYS`.

Measured before this policy: an unreachable Redis added ~2s to every ingested event, dropping ingestion from ~76 events/s to ~0.5 because each write awaited a doomed invalidation.

## Follow-ups
- Add cache hit ratio and invalidation count panels to Grafana.
- Revisit selective invalidation strategy if key cardinality grows.
