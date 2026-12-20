output "kubeconfig_path" {
  description = "kubeconfig written by kind; use with: export KUBECONFIG=$(terraform output -raw kubeconfig_path)"
  value       = kind_cluster.this.kubeconfig_path
}

output "board_url" {
  description = "Where the board is served once the app chart is installed with values-local.yaml."
  value       = "http://outagewatch.localtest.me:${var.http_port}/"
}
