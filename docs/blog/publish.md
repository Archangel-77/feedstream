# Publishing checklist — "Three bugs that only appeared in production"

The article lives in [`devto-post.md`](devto-post.md), fully formatted for Dev.to (front matter included). The earlier, narrower draft is in [`circuit-breaker-dedup-lessons.md`](circuit-breaker-dedup-lessons.md) and can serve as a fallback topic.

## Front matter (already in `devto-post.md`)

```yaml
---
title: Three bugs that only appeared in production (and how I found them)
published: false
description: My CI was green and my service was ingesting nothing...
tags: python, backend, devops, observability
cover_image: https://raw.githubusercontent.com/Archangel-77/feedstream/main/docs/images/grafana-dashboard.png
---
```

Dev.to allows a maximum of **four** tags. `python`, `backend`, `devops`, `observability` are all high-traffic and relevant. Leave `published: false` until you have read through the rendered preview; flip it to `true` to publish.

## Steps

1. Open <https://dev.to/new> and switch the editor to **Markdown** (`...` menu → *Markdown*), or paste the file body into the classic editor.
2. Paste the entire contents of [`devto-post.md`](devto-post.md), front matter included. Dev.to reads the YAML block automatically and pre-fills title, tags, description, and cover image.
3. Confirm the cover image renders (it is the live Grafana dashboard captured from the local stack).
4. Add a canonical URL **only** if you publish this same article elsewhere first. For an original post, leave it blank.
5. Publish, then:
   - Add the published URL to `README.md` (the blog link in the ADR list).
   - Tick the blog item in [`docs/career/week6-rollout-checklist.md`](../career/week6-rollout-checklist.md).
   - Cross-post a short version to LinkedIn using [`docs/career/linkedin-post.md`](../career/linkedin-post.md) and link the Dev.to article in the first comment.

## Why this angle

Posts about *what was built* are common. Posts about *what broke in production and how it was found* are rare, and they demonstrate the judgement reviewers actually screen for: recognising that a green build does not prove a working system.

Every number in the article was measured — see the claims table at the bottom of [`docs/career/linkedin-post.md`](../career/linkedin-post.md) for the provenance of each one.

## Do not claim

- 24/7 uptime — the free tier sleeps after 15 minutes idle. The article states this explicitly.
- Throughput figures from the local machine as if they were production numbers.
- The `feedstream.fly.dev` hostname: that app no longer exists.

