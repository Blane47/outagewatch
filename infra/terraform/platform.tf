# Cluster add-ons the app relies on. Chart versions are pinned so every member of the
# team gets the same platform; bump them in a PR, never by running "latest".

resource "helm_release" "ingress_nginx" {
  name             = "ingress-nginx"
  repository       = "https://kubernetes.github.io/ingress-nginx"
  chart            = "ingress-nginx"
  version          = "4.15.1"
  namespace        = "ingress-nginx"
  create_namespace = true
  wait             = true
  timeout          = 600

  # kind has no cloud load balancer: run the controller on the node's ports 80/443.
  values = [yamlencode({
    controller = {
      hostPort                 = { enabled = true }
      service                  = { type = "NodePort" }
      nodeSelector             = { "ingress-ready" = "true" }
      tolerations              = [{ key = "node-role.kubernetes.io/control-plane", operator = "Equal", effect = "NoSchedule" }]
      watchIngressWithoutClass = false
      admissionWebhooks        = { enabled = true }
      metrics                  = { enabled = true }
      # Refuse over-limit clients with 429, not the default 503: 503 would count
      # against the availability SLO, 429 is the limit working as designed.
      config = { "limit-req-status-code" = "429", "limit-conn-status-code" = "429" }
    }
  })]
}

resource "helm_release" "cert_manager" {
  name             = "cert-manager"
  repository       = "https://charts.jetstack.io"
  chart            = "cert-manager"
  version          = "v1.22.0"
  namespace        = "cert-manager"
  create_namespace = true
  wait             = true
  timeout          = 600

  values = [yamlencode({
    crds = { enabled = true }
  })]
}

resource "helm_release" "monitoring" {
  count            = var.enable_monitoring ? 1 : 0
  name             = "kube-prometheus-stack"
  repository       = "https://prometheus-community.github.io/helm-charts"
  chart            = "kube-prometheus-stack"
  version          = "96.9.1"
  namespace        = "monitoring"
  create_namespace = true
  wait             = true
  timeout          = 900

  values = [yamlencode({
    alertmanager = { enabled = true }
    grafana = {
      sidecar = { dashboards = { enabled = true, label = "grafana_dashboard", searchNamespace = "ALL" } }
    }
    prometheus = {
      prometheusSpec = {
        retention = "7d" # matches the 7-day SLO window
      }
    }
  })]
}

resource "helm_release" "argocd" {
  count            = var.enable_argocd ? 1 : 0
  name             = "argocd"
  repository       = "https://argoproj.github.io/argo-helm"
  chart            = "argo-cd"
  version          = "10.20.12"
  namespace        = "argocd"
  create_namespace = true
  wait             = true
  timeout          = 900
}
