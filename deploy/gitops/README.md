# GitOps (Argo CD)

These Applications tell Argo CD to keep the cluster equal to what is in Git. Nobody runs
`helm upgrade` by hand against dev or prod: a merged PR changes Git, Argo CD applies it.

- `outagewatch-dev.yaml` follows `main` and the `main` image tag: every merge reaches dev.
- `outagewatch-prod.yaml` follows `values-prod.yaml`, where the image tag/digest only
  changes through a reviewed PR. Promotion to prod = a PR that edits that file.

The proposal plans a separate `outagewatch-config` repository for these values. Until the
team creates it, both Applications point at this repository; moving them later only means
changing `repoURL` and `path`.

    kubectl apply -n argocd -f deploy/gitops/
