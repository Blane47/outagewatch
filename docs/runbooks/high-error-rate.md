# Runbook: report submissions failing (OutageWatchErrorBudgetBurn, ApiCapacityLow)

1. **How bad?** Grafana → OutageWatch → "HTTP responses by status". 5xx on `/api/reports` only,
   or on everything?
2. **Are API pods ready?**
   `kubectl -n outagewatch get pods -l app.kubernetes.io/component=api`
   Not ready → `kubectl -n outagewatch describe pod <pod>`; look at the readiness probe events.
3. **Database?** `kubectl -n outagewatch exec deploy/ow-outagewatch-api -c api -- python -c "import urllib.request as u; print(u.urlopen('http://127.0.0.1:8000/readyz').read())"`
   `not ready / OperationalError` → Postgres is down or out of connections. Check the
   Postgres pod (dev) or the managed database (prod).
4. **Just deployed?** `kubectl -n outagewatch rollout history deploy/ow-outagewatch-api`.
   If errors started with the rollout: roll back in Git (revert the PR; Argo CD syncs), or
   in an emergency `kubectl -n outagewatch rollout undo deploy/ow-outagewatch-api` and
   follow up with the Git revert so Argo CD does not re-apply the bad version.
5. Redis down does **not** cause 5xx (ADR 0003); look elsewhere.
6. Afterwards: write a short incident note (what, impact, cause, fix, follow-up) in `docs/incidents/`.
