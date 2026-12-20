# Working on OutageWatch

## The flow

1. Pick or open an issue. Branch from `main`: `feat/board-filters`, `fix/worker-window`.
2. Commit with [Conventional Commits](https://www.conventionalcommits.org/):
   `feat(api): ...`, `fix(worker): ...`, `docs: ...`, `ci: ...`, `chore: ...`.
3. `make lint test` before you push. The gitleaks hook (`pre-commit install`) blocks secrets.
4. Open a PR. It needs **green CI and one approval from another member**. Nobody merges
   their own PR without a review, and nobody pushes straight to `main` (branch protection).
5. Merge with "Rebase and merge" so `main` stays linear.

## Rules the team agreed in the proposal

- **Only submit what you can explain.** The viva can ask any member about any line.
- **AI use is declared** in [docs/ai-usage.md](docs/ai-usage.md): what tool, what for, what you
  changed afterwards.
- **Database changes are expand/contract.** A release may add columns or tables; it may not
  drop or rename something the previous release still reads. Removal comes one release later.
- **Areas are configuration.** Adding a neighbourhood is a values change, not a code change.

## Who owns what

| Area | Owner | Main folders |
|---|---|---|
| Leader; CI/CD, GitOps, report | Suh Blane Sanyang | `.github/`, `deploy/gitops/`, `docs/` |
| API | Mangombo Agborenoh | `api/` |
| Web page | Fonki Graziella | `web/` |
| Worker, tests, k6 | Kamto Jeremie | `worker/`, `loadtest/` |
| Networking, ingress, TLS, Terraform | Wamba Kenu Casey | `infra/`, `deploy/helm/.../ingress.yaml` |
| Monitoring, game day | Akou Luc Brian Ache | `deploy/helm/.../files/`, `docs/runbooks/` |

Owners review PRs in their area; anyone may contribute anywhere.
