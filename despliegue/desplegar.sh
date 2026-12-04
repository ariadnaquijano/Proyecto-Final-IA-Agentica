#!/usr/bin/env bash
# Despliega el sistema de los tres agentes en Cloud Run desde la raíz del repositorio.
#
#   PROYECTO=mi-proyecto-gcp bash despliegue/desplegar.sh
#
# Requisitos: gcloud instalado y con sesión iniciada (gcloud auth login), un proyecto de Google
# Cloud con facturación activa y la API key de Gemini en la variable GOOGLE_API_KEY o en .env.
set -euo pipefail

PROYECTO="${PROYECTO:?Define PROYECTO con el id del proyecto de Google Cloud}"
REGION="${REGION:-us-central1}"
SERVICIO="${SERVICIO:-seguimiento-cronico}"
SECRETO="${SECRETO:-gemini-api-key}"

cd "$(dirname "$0")/.."

if [ -z "${GOOGLE_API_KEY:-}" ] && [ -f .env ]; then
  GOOGLE_API_KEY="$(grep -E '^GOOGLE_API_KEY=' .env | head -1 | cut -d= -f2- | tr -d '"'"'"' ')"
fi
: "${GOOGLE_API_KEY:?Define GOOGLE_API_KEY o ponla en .env}"

gcloud config set project "$PROYECTO"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com secretmanager.googleapis.com

# La llave va a Secret Manager: no queda en la imagen ni en la configuración del servicio.
if gcloud secrets describe "$SECRETO" >/dev/null 2>&1; then
  printf %s "$GOOGLE_API_KEY" | gcloud secrets versions add "$SECRETO" --data-file=-
else
  printf %s "$GOOGLE_API_KEY" | gcloud secrets create "$SECRETO" --data-file=-
fi
NUMERO="$(gcloud projects describe "$PROYECTO" --format='value(projectNumber)')"
gcloud secrets add-iam-policy-binding "$SECRETO" \
  --member="serviceAccount:${NUMERO}-compute@developer.gserviceaccount.com" \
  --role=roles/secretmanager.secretAccessor >/dev/null

# Una sola instancia: la base de trabajo es un archivo SQLite dentro del contenedor.
# 900 s de tiempo límite: la cadena puede tardar hasta 180 s por agente más la aprobación.
gcloud run deploy "$SERVICIO" \
  --source . \
  --region "$REGION" \
  --memory 2Gi --cpu 2 \
  --timeout 900 \
  --min-instances 0 --max-instances 1 --concurrency 4 \
  --set-secrets "GOOGLE_API_KEY=${SECRETO}:latest" \
  --allow-unauthenticated

gcloud run services describe "$SERVICIO" --region "$REGION" --format='value(status.url)'
