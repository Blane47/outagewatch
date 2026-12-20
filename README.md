# OutageWatch Buea

Residents report power and water outages from their phone; reports for the same
neighbourhood are grouped into one incident, and a live board shows what is out, where,
and for how long. No account needed.

CEC437 DevOps group project, University of Buea. The app is deliberately small; the point
is the delivery pipeline around it, from commit to a signed image running on Kubernetes,
watched by Prometheus.

## Run it

```bash
make venv          # once: Python virtualenv for tests and lint
make up            # whole stack at http://localhost:8080
make test          # 41 tests against real Postgres and Redis
make down
```

Kubernetes on your machine (kind, created by Terraform):

```bash
make kind-up       # cluster + ingress-nginx + cert-manager
make kind-deploy   # build, load and install the Helm chart
# board: http://outagewatch.localtest.me:8088/
make load          # k6: 50 users, checks p95 < 300 ms
```

## How it works

```mermaid
flowchart LR
  U[Phone browser] -->|HTTPS| I[Ingress<br/>edge rate limit]
  I -->|/| W[web<br/>nginx, static page]
  I -->|/api| A[api x3<br/>FastAPI]
  A -->|save report| P[(Postgres)]
  A -->|queue id| R[(Redis)]
  R -->|BRPOP| K[worker<br/>groups reports]
  K --> P
  K -.->|sweep: reports that missed the queue| P
  M[Prometheus] -.->|/metrics| A & K
```

1. `POST /api/reports` saves the report in Postgres, pushes its id onto a Redis list and
   returns `202` straight away.
2. The worker pops the id and attaches the report to an open incident for the same area and
   utility reported within 2 hours, or opens a new one. At 3 reports the incident is
   **confirmed** and appears on the board.
3. Three "It's back" votes close an incident; so do 6 hours without a new report.
4. If Redis loses a message, or is down, nothing is lost: the worker sweeps Postgres every
   30 s for reports that were never grouped. See [ADR 0001](docs/adr/0001-queue-plus-sweep.md).

| Endpoint | What it does |
|---|---|
| `GET /api/areas` | Configured neighbourhoods and utilities |
| `POST /api/reports` | Report an outage (`area`, `utility`, optional `note` ≤ 140 chars). 5 per device per hour |
| `GET /api/incidents` | The board: confirmed incidents (`?include_pending=true`, `?area=`, `?utility=`) |
| `POST /api/incidents/{id}/restored` | "It's back" vote, one per device |
| `GET /api/admin/reports`, `POST /api/admin/reports/{id}/hide` | Spam moderation, `Authorization: Bearer <ADMIN_TOKEN>` |
| `/healthz`, `/readyz`, `/metrics` | Liveness, readiness, Prometheus |

## What is where

| Path | What |
|---|---|
| `api/` | FastAPI service, SQL migrations, tests |
| `worker/` | Grouping/closing worker, tests |
| `web/` | Static page served by unprivileged nginx (also the edge limit in Compose) |
| `compose.yaml` | Whole stack locally; `compose.dev.yaml` adds host ports for tests |
| `.github/workflows/ci.yml` | Lint → tests per component → chart and Terraform checks → per-component image: scan, push, SBOM, cosign signature |
| `deploy/helm/outagewatch/` | Helm chart; `values-local/dev/prod.yaml` per environment; alerts and Grafana dashboard in `files/` |
| `deploy/cluster/` | Namespace, RBAC roles, Kyverno policies |
| `deploy/gitops/` | Argo CD Applications for dev and prod |
| `infra/terraform/` | kind cluster plus ingress-nginx, cert-manager, optional monitoring and Argo CD |
| `loadtest/` | k6 script |
| `docs/` | Architecture, ADRs, SLOs, runbooks, game day, lab-session mapping, AI-use log |

## Targets (from the proposal)

| Target | How it is checked |
|---|---|
| 99% of report submissions succeed over 7 days | Prometheus recording rules + burn-rate alert ([docs/slo.md](docs/slo.md)) |
| p95 < 300 ms at 50 users | `make load` (k6 thresholds fail the run otherwise) |
| No failed requests during a deploy or node drain | `maxUnavailable: 0`, readiness probes, preStop delay, PDBs ([docs/runbooks/game-day.md](docs/runbooks/game-day.md)) |
| No secrets in Git; images scanned and signed | gitleaks hook, Trivy gate in CI, cosign keyless signing, Kyverno verification |

## Team

See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow and who owns which part.
