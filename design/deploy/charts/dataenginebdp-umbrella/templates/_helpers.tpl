{{/*
dataenginebdp-umbrella 平台级（cluster-scoped）模板公共 helper。
2026-12-31 新增：umbrella 既有 Chart 增加 templates/priorityclass.yaml 后，按
design/deploy/charts/_validate_charts.py 的必需模板规则补 _helpers.tpl。
*/}}
{{- define "dataenginebdp-umbrella.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "dataenginebdp-umbrella.labels" -}}
app.kubernetes.io/name: {{ include "dataenginebdp-umbrella.name" . }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}
