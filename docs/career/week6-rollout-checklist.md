# Week 6 Rollout Checklist

Use this checklist to complete final visibility and feedback tasks outside the repository.

## 1) Publish the blog post

- [ ] Publish `docs/blog/circuit-breaker-dedup-lessons.md` on Dev.to or Medium.
- [ ] Add the live blog URL to `README.md`.
- [ ] Add repository link in the published article.

## 2) GitHub profile updates

- [ ] Pin `feedstream` in profile repositories.
- [ ] Add one-line project summary to profile README.
- [ ] Include live demo URL and architecture/observability highlights.

## 3) CV update

- [ ] Add `feedstream` under Projects/Experience.
- [ ] Include 3 impact bullets:
- Built resilient real-time ingestion with idempotent writes and circuit breaker.
- Implemented cursor pagination + Redis caching for query performance.
- Added Prometheus/Grafana observability and a Fly.io deployment configuration (app + worker + retention processes).

## 2b) Redeploy the hosted instance (blocking for any "live" link)

- [ ] Recreate the Fly app and `FLY_API_TOKEN` per README -> Deployment -> First-time setup.
- [ ] Confirm `/healthz` returns 200 and `/metrics` has non-zero ingestion counters.
- [ ] Add the live URL back to `README.md` and re-enable auto-deploy on `main`.

## 4) LinkedIn update

- [ ] Add project to Featured section with live URL.
- [ ] Add one short post summarizing the technical problem solved.
- [ ] Include stack keywords (FastAPI, PostgreSQL, Redis, Prometheus, Grafana).

## 5) Feedback request

Send this message to one developer reviewer:

> I just finished a production-style backend portfolio project (`feedstream`): live ingestion from AIS maritime data, idempotent storage, retry/circuit breaker, caching, and observability.  
> Could you review the repo as if hiring a junior backend engineer and tell me if it would get an interview?  
> I would especially value feedback on architecture clarity, test quality, and production readiness.

- [ ] Incorporate feedback into docs or code.
- [ ] Record final improvements in changelog/release notes.
