# ADR 0002: Run migrations in an initContainer, expand/contract only

**Status:** accepted · **Date:** 2026-12-20

## Context
A Helm `pre-upgrade` hook Job is the usual home for migrations, but on a first install the
hook runs before the in-cluster Postgres exists, and Argo CD's PostSync hooks wait for
healthy pods, which never become ready without the schema. Both orders deadlock.

## Decision
Each API pod runs `python -m app.migrate` as an **initContainer**. The script takes a
Postgres advisory lock, applies any new `migrations/*.sql` in order inside a transaction,
and records them in `schema_migrations`. Three pods starting together apply each file
exactly once; the others wait for the lock and find nothing to do. `/readyz` checks that
`schema_migrations` exists, so a pod is never ready on an unmigrated database.

Migrations must be **expand/contract**: during a rolling update old and new pods run at the
same time, so a release may only *add* (nullable columns, tables, indexes created
`CONCURRENTLY` in their own file). Dropping or renaming happens in a later release, once no
running version reads the old shape. Session 13 practises this on a real column.

## Consequences
- Works the same with plain Helm, Argo CD and Compose (the `migrate` service).
- A broken migration stops the *first new* pod in Init, while old pods keep serving:
  `maxUnavailable: 0` means users see no outage, and the rollout simply stalls.
