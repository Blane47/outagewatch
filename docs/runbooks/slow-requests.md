# Runbook: p95 above 300 ms (OutageWatchSlowRequests)

1. Grafana → "Latency p50 / p95 by route": one route or all?
2. **CPU throttling?** `kubectl -n outagewatch top pods`. API pods at their CPU limit →
   in prod the HPA should be adding pods (`kubectl -n outagewatch get hpa`); in dev raise
   `api.replicas`.
3. **Board slow only?** `/api/incidents` reads notes per incident. Many open incidents →
   check `EXPLAIN ANALYZE` on the board query; the `reports_incident_idx` index must exist.
4. **Database pool exhausted?** API logs showing `PoolTimeout` → too many slow queries or too
   few connections (`max_size=10` per pod in `app/main.py`).
