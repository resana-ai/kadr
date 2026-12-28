{{- define "kadr.name" -}}
{{- .Chart.Name -}}
{{- end -}}

{{- define "kadr.fullname" -}}
{{- if contains .Chart.Name .Release.Name -}}
{{- .Release.Name | trunc 50 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 50 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{- define "kadr.labels" -}}
app.kubernetes.io/name: {{ include "kadr.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: resana
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" }}
{{- end -}}

{{- define "kadr.selectorLabels" -}}
app.kubernetes.io/name: {{ include "kadr.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "kadr.image" -}}
{{- $root := index . 0 -}}
{{- $name := index . 1 -}}
{{- $img := $root.Values.image -}}
{{- $pins := $img.digests | default dict -}}
{{- $repo := printf "%s/%s/%s" $img.registry $img.repository $name -}}
{{- if hasKey $pins $name -}}
  {{- $digest := index $pins $name -}}
  {{- if not (regexMatch "^sha256:[0-9a-f]{64}$" $digest) -}}
    {{- fail (printf "Invalid image.digests.%s, expected sha256 and 64 lowercase hex characters" $name) -}}
  {{- end -}}
  {{- printf "%s@%s" $repo $digest -}}
{{- else if $img.requireDigests -}}
  {{- fail (printf "Missing image.digests.%s" $name) -}}
{{- else -}}
  {{- printf "%s:%s" $repo ($img.tag | default $root.Chart.AppVersion) -}}
{{- end -}}
{{- end -}}

{{- define "kadr.secretName" -}}
{{- .Values.secrets.existingSecret | default (printf "%s-secrets" (include "kadr.fullname" .)) -}}
{{- end -}}

{{- define "kadr.url" -}}
{{- printf "https://%s" . -}}
{{- end -}}

{{- define "kadr.envFrom" -}}
- configMapRef: { name: {{ include "kadr.fullname" . }}-config }
- secretRef: { name: {{ include "kadr.secretName" . }} }
{{- end -}}

{{- define "kadr.containerSecurity" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities: { drop: ["ALL"] }
{{- end -}}
