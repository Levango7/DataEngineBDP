{{/*
Expand the name of the chart.
*/}}
{{- define "milvus.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/*
Fully qualified app name.
*/}}
{{- define "milvus.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- $name := default .Chart.Name .Values.nameOverride -}}
{{- if contains $name .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
Chart labels.
*/}}
{{- define "milvus.labels" -}}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{ include "milvus.selectorLabels" . }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service | quote }}
{{- end -}}

{{/*
Selector labels.
*/}}
{{- define "milvus.selectorLabels" -}}
app.kubernetes.io/name: {{ include "milvus.name" . | quote }}
app.kubernetes.io/instance: {{ .Release.Name | quote }}
{{- end -}}

{{/*
ConfigMap name.
*/}}
{{- define "milvus.configmapName" -}}
{{- printf "%s-config" (include "milvus.fullname" .) -}}
{{- end -}}

{{/*
Service name.
*/}}
{{- define "milvus.serviceName" -}}
{{- include "milvus.fullname" . -}}
{{- end -}}

{{/*
Service account name.
*/}}
{{- define "milvus.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{- default (include "milvus.fullname" .) .Values.serviceAccount.name -}}
{{- else -}}
{{- default "default" .Values.serviceAccount.name -}}
{{- end -}}
{{- end -}}

{{/*
内嵌依赖地址：etcd / S3。
值为空时用同一 release 内的内嵌部署服务名（<fullname>-etcd / <fullname>-s3）。
*/}}
{{- define "milvus.etcdEndpoint" -}}
{{- if .Values.etcd.endpoints -}}
{{- .Values.etcd.endpoints -}}
{{- else -}}
{{- printf "%s-etcd:2379" (include "milvus.fullname" .) -}}
{{- end -}}
{{- end -}}

{{- define "milvus.s3Endpoint" -}}
{{- if .Values.s3.address -}}
{{- .Values.s3.address -}}
{{- else -}}
{{- printf "%s-s3:9000" (include "milvus.fullname" .) -}}
{{- end -}}
{{- end -}}

{{/*
Name of the Secret holding the S3 credentials: an existing Secret, or the one this chart creates.
Shared by the embedded RustFS workload and the Milvus main process.
*/}}
{{- define "milvus.s3SecretName" -}}
{{- .Values.s3.credentials.existingSecret | default (printf "%s-s3-creds" (include "milvus.fullname" .)) -}}
{{- end -}}

{{/*
Name of the Secret holding the Milvus root password (issue #1102): an existing Secret,
or the one this chart creates when auth.authorizationEnabled is true.
*/}}
{{- define "milvus.authSecretName" -}}
{{- .Values.auth.existingSecret | default (printf "%s-auth" (include "milvus.fullname" .)) -}}
{{- end -}}

{{- define "milvus.dataVolumeName" -}}
{{- printf "%s-data" (include "milvus.fullname" .) -}}
{{- end -}}
