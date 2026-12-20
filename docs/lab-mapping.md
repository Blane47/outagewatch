# How the project follows the lab (Sessions 1 to 16)

| Session | Lab topic | In this repository | State |
|---|---|---|---|
| 1 | Version control | `.pre-commit-config.yaml` (gitleaks), PR template, CODEOWNERS, branch rules in CONTRIBUTING | Ready; branch protection is set on GitHub once the repo exists |
| 2 | CI pipeline | `.github/workflows/ci.yml`: lint, a test job per component with real Postgres/Redis, coverage ≥ 85% | Ready, not yet run on GitHub |
| 3 | Container images | Multi-stage, non-root (uid 10001 / nginx 101) images; `.dockerignore`; Trivy gate | Built and verified locally |
| 4 | Compose | `compose.yaml` with health checks, one-shot `migrate`, `compose.dev.yaml` | Verified end to end |
| 5 | Kubernetes basics | Deployments, Services, probes, 3 API replicas | Verified on kind |
| 6 | Scaling and safety | HPA (prod), PDBs, requests/limits, Kyverno policies, RBAC roles, NetworkPolicies | Chart verified; Kyverno to install in that session |
| 7 | Helm | `deploy/helm/outagewatch` with local/dev/prod values | Lints and installs |
| 8 | Terraform | `infra/terraform`: kind + platform add-ons (LocalStack/AWS optional extension) | Applied locally |
| 9 | Ingress and TLS | ingress-nginx, edge limit, cert-manager annotation (`values-prod`) | Ingress verified; a ClusterIssuer is set up in that session |
| 10 | Configuration management | Not started: Ansible/Packer "light" per the proposal | To do |
| 11 | Monitoring | ServiceMonitors, Grafana dashboard (reports/min, incidents, latency, queue depth) | Ready; `enable_monitoring=true` installs the stack |
| 12 | Alerts and game day | `files/alerts.yaml`, `docs/runbooks/` | Runbooks written; game day to run |
| 13 | Zero-downtime migration | Migration runner + expand/contract rules (ADR 0002) | Runner ready; the practice migration is that session's task |
| 14 | Supply chain | SBOM (Syft) and cosign keyless signing in CI, Kyverno verifyImages | Ready, not yet run on GitHub |
| 15 | GitOps | `deploy/gitops/` Argo CD Applications | Ready; `enable_argocd=true` installs Argo CD |
| 16 | Capstone | README, ADRs, SLOs, runbooks; report and contributions table | Report to write |
