# Game day (Session 12)

Run each experiment against the kind cluster while k6 runs (`make load` in another
terminal). For each: write the hypothesis first, then what actually happened.

| # | Break this | Hypothesis | Check |
|---|---|---|---|
| 1 | `kubectl -n outagewatch rollout restart deploy/ow-outagewatch-api` | No failed requests (maxUnavailable 0, readiness, preStop) | k6 `http_req_failed` = 0 |
| 2 | `kubectl -n outagewatch delete pod -l app.kubernetes.io/component=api --wait=false` (all 3) | Brief 5xx burst; PDB does **not** protect against direct deletes, only evictions | k6 errors > 0: explain why |
| 3 | `kubectl -n outagewatch scale deploy/ow-outagewatch-redis --replicas=0` for 2 min | Reports still 202; board stops updating; after scale-up the sweep catches up within ~60 s | Queue depth, worker logs `redis_unavailable` |
| 4 | `kubectl -n outagewatch scale deploy/ow-outagewatch-worker --replicas=0` for 3 min | `OutageWatchWorkerMissing` fires after 5 min; reports pile up in Postgres, none lost | Alertmanager, then `SELECT count(*) FROM reports WHERE incident_id IS NULL` |
| 5 | `kubectl drain <node> --ignore-daemonsets --delete-emptydir-data` (multi-node cluster) | Evictions respect PDBs: at least 2 API pods stay up | k6 errors = 0 |
| 6 | Deploy an image whose `/readyz` always fails | Rollout stalls at the first new pod; old pods keep serving | `rollout status` hangs, k6 clean; then roll back via Git |

Record the results in `docs/game-day-results.md`, with screenshots of the Grafana panels.
