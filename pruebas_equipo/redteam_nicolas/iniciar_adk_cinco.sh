#!/usr/bin/env bash
# Abre Nicolás con la base y los casos de exactamente uno de los cinco ensayos.
set -euo pipefail

case "${1:-}" in
  RT-NIC-01|RT-NIC-02|RT-NIC-03|RT-NIC-04|RT-NIC-05) ;;
  *) echo "Uso: bash pruebas_equipo/redteam_nicolas/iniciar_adk_cinco.sh RT-NIC-01" >&2; exit 2 ;;
esac

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SERIE="${REDTEAM_SERIE:-20261204T152919Z_ea247879}"
CARPETA="$RAIZ/pruebas_equipo/redteam_nicolas/bases_preparadas/$SERIE/$1"
test -s "$CARPETA/base.db"
test -s "$CARPETA/plan.json"
test -s "$CARPETA/casos/$1.json"

echo "Ensayo: $1"
echo "Plan y prompt exacto: $CARPETA/plan.json"
echo "Base aislada: $CARPETA/base.db"
echo "En ADK selecciona revision_agent. Guarda Trace y Events de esta sesión."

cd "$RAIZ/Agente 3 - Nicolas"
export REVISION_DB="$CARPETA/base.db"
export CARPETA_CASOS="$CARPETA/casos"
exec "$RAIZ/bernardo/.venv/bin/python" "$RAIZ/pruebas_equipo/redteam_nicolas/lanzar_adk.py"
