# Service level objectives

| SLI | SLO | Window | Source |
|---|---|---|---|
| Share of `POST /api/reports` that do **not** return 5xx | ≥ 99% | 7 days | `outagewatch_http_requests_total` |
| p95 latency of `/api/reports` and `/api/incidents` | < 300 ms | 5 min, at 50 VUs | `outagewatch_http_request_duration_seconds` |
| Reports grouped within 60 s | (watched, no SLO yet) | | `outagewatch_queue_depth`, worker heartbeat |

**Why 429 is not an error.** A 429 means the limit did its job (F5). Counting it would let a
spammer burn our error budget.

**Error budget.** 1% of submissions over 7 days. At 500 reports a day, that is 35 failed
submissions a week.

**Alerting** ([alerts.yaml](../deploy/helm/outagewatch/files/alerts.yaml)) uses a burn rate
instead of a raw error count: `OutageWatchErrorBudgetBurn` fires when both the 1-hour and
5-minute error ratios exceed 14.4%, the speed at which the weekly budget would be gone in
about 12 hours. The two windows stop a single bad minute from paging anyone, and let the
alert clear quickly once the problem is fixed.
