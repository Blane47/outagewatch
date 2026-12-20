# Runbook: worker stuck, missing, or queue backing up

**Symptoms:** new reports are accepted but never appear on the board; `outagewatch_queue_depth`
keeps rising; `OutageWatchWorkerStuck` or `OutageWatchWorkerMissing` fires.

1. `kubectl -n outagewatch get pods -l app.kubernetes.io/component=worker`
   CrashLoopBackOff → `kubectl -n outagewatch logs <pod> --previous`.
2. Logs show `redis_unavailable` or `maintenance_failed` → the dependency is the problem,
   not the worker. Nothing is lost: once it is back, the sweep groups every waiting report.
3. Liveness restarts but no errors → the loop is blocked; capture `kubectl logs` before the
   next restart and open an issue.
4. Backlog with a healthy worker → scale out: `worker.replicas: 2` in values (safe: see ADR 0001).
