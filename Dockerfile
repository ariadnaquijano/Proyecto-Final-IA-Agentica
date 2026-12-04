# Imagen del sistema de los tres agentes para Cloud Run.
# Sirve la misma interfaz de adk web que se usa en local, con el agente raíz apps/equipo.
# Construcción y despliegue: despliegue/desplegar.sh (instrucciones en despliegue/README.md).

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface \
    EMBEDDINGS=local \
    REVISOR="Personal de Consulta Externa (Cloud Run)"

WORKDIR /app

# torch solo para CPU: la versión por defecto trae CUDA y hace la imagen varias veces más grande.
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch

COPY requirements.txt ./
COPY agente_seguimiento/requirements.txt agente_seguimiento/
COPY bernardo/requirements.txt bernardo/requirements-test.txt bernardo/
RUN pip install -r requirements.txt

COPY . .

# El índice del manual (ChromaDB) y el modelo de embeddings quedan dentro de la imagen, así la
# primera consulta no tiene que descargar 490 MB ni construir el índice.
RUN cd bernardo && python ingest.py

# Cloud Run indica el puerto en la variable PORT.
CMD ["sh", "-c", "adk web --host 0.0.0.0 --port ${PORT:-8080} apps"]
