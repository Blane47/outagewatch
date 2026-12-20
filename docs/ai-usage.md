# AI use declaration

The proposal commits the team to declaring every use of AI tools, and to submitting only
what we can explain. Add a row whenever an AI tool writes or changes something in this
repository. "What we changed" is the important column: it shows the work is ours.

| Date | Who | Tool | What it produced | What we checked or changed afterwards |
|---|---|---|---|---|
| 2026-12-20 | Suh Blane Sanyang (leader) | Claude (Anthropic), via Claude Code | First version of the whole repository from the approved proposal: API, worker, web page, tests, Dockerfiles, Compose, CI workflow, Helm chart, Terraform, Kyverno/RBAC, Argo CD apps, alerts, dashboard, k6 script, these docs | Ran locally: 41 tests pass; Compose stack smoke-tested (grouping, limits, admin, headers); chart installed on kind with a rolling restart under load. **Each owner still has to read, run and be able to explain their part before the first PR is merged** (see the checklist below). |

## Ownership check before the first merge

Each member ticks their line after reading their folders, running them, and making at
least one change of their own (a fix, a test, a clearer name, a comment).

- [ ] API (`api/`): Mangombo Agborenoh
- [ ] Web page (`web/`): Fonki Graziella
- [ ] Worker, tests, k6 (`worker/`, `loadtest/`): Kamto Jeremie
- [ ] Ingress, TLS, Terraform (`infra/`, ingress template): Wamba Kenu Casey
- [ ] Monitoring, alerts, game day (`files/`, `docs/runbooks/`): Akou Luc Brian Ache
- [ ] CI/CD, GitOps, report (`.github/`, `deploy/gitops/`): Suh Blane Sanyang
