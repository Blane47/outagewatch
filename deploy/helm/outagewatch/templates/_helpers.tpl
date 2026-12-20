{{- define "ow.fullname" -}}
{{- if contains "outagewatch" .Release.Name -}}
{{- .Release.Name | trunc 50 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-outagewatch" .Release.Name | trunc 50 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{- define "ow.labels" -}}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version }}
app.kubernetes.io/name: outagewatch
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: outagewatch
{{- end -}}

{{/* Usage: include "ow.selector" (dict "root" $ "component" "api") */}}
{{- define "ow.selector" -}}
app.kubernetes.io/name: outagewatch
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end -}}

{{/* Image by digest when one is set, by tag otherwise. */}}
{{- define "ow.image" -}}
{{- $img := printf "%s/outagewatch-%s" .root.Values.image.registry .component -}}
{{- $digest := get .root.Values.image.digests .component -}}
{{- if $digest -}}{{ printf "%s@%s" $img $digest }}{{- else -}}{{ printf "%s:%s" $img .root.Values.image.tag }}{{- end -}}
{{- end -}}

{{- define "ow.secretName" -}}
{{- .Values.secret.existingSecret | default (printf "%s-secrets" (include "ow.fullname" .)) -}}
{{- end -}}

{{/* Locked-down container defaults, shared by every container in the chart. */}}
{{- define "ow.containerSecurity" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities:
  drop: ["ALL"]
{{- end -}}

{{- define "ow.podSecurity" -}}
runAsNonRoot: true
runAsUser: {{ .uid }}
runAsGroup: {{ .uid }}
{{- if .fsGroup }}
fsGroup: {{ .uid }}
{{- end }}
seccompProfile:
  type: RuntimeDefault
{{- end -}}
