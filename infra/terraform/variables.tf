variable "cluster_name" {
  description = "Name of the local kind cluster."
  type        = string
  default     = "outagewatch"
}

variable "node_image" {
  description = "kind node image (Kubernetes version)."
  type        = string
  default     = "kindest/node:v1.37.0"
}

variable "http_port" {
  description = "Host port that reaches the ingress controller over HTTP."
  type        = number
  default     = 8088
}

variable "https_port" {
  description = "Host port that reaches the ingress controller over HTTPS."
  type        = number
  default     = 8443
}

variable "enable_monitoring" {
  description = "Install kube-prometheus-stack (needs about 1.5 GB more RAM)."
  type        = bool
  default     = false
}

variable "enable_argocd" {
  description = "Install Argo CD for the GitOps sessions."
  type        = bool
  default     = false
}
