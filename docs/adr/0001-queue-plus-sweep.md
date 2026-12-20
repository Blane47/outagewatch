# ADR 0001: Redis queue for speed, Postgres sweep for safety

**Status:** accepted · **Date:** 2026-12-20

## Context
Reports must be accepted fast (p95 < 300 ms) and none may be lost (99% submission SLO).
Grouping a report needs a lock and two or three queries, which we do not want on the
request path. A Redis list is a simple queue, but a message popped by a worker that then
crashes is gone, and Redis itself can be down.

## Decision
The API **saves the report in Postgres first**, then pushes its id to Redis. The worker
groups ids from the queue, and every 30 s also **sweeps Postgres** for reports older than
30 s that are still ungrouped. Grouping is idempotent (`incident_id IS NULL` check with
`FOR UPDATE SKIP LOCKED`), so a report seen by both paths is grouped once.

## Consequences
- Redis down: reports still succeed; grouping is delayed by up to ~60 s instead of lost.
- Worker crash mid-report: the transaction rolls back; the sweep picks the report up.
- Several workers are safe: row locks per report plus an advisory lock per area+utility
  stop two workers opening duplicate incidents.
- Cost: one cheap indexed query every 30 s (`reports_unprocessed_idx`).
