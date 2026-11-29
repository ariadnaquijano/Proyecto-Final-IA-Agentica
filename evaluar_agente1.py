"""Evalua el Agente 1 con los 15 casos; la verdad nunca se envia al modelo."""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import statistics
import zipfile

from dotenv import load_dotenv

from agente_seguimiento.instrucciones import INSTRUCCIONES
from agente_seguimiento.servicio import investigar_caso


RAIZ = Path(__file__).resolve().parent
MIEMBRO_CASOS = "datos_proyecto/evaluacion/casos_prueba.json"


def cargar_casos_evaluador() -> list[dict]:
    """Lee las respuestas solo en el proceso evaluador, no en herramientas ni prompts."""
    with zipfile.ZipFile(RAIZ / "datos_proyecto.zip") as paquete:
        return json.loads(paquete.read(MIEMBRO_CASOS).decode("utf-8"))


def _caso_para_agente(caso: dict) -> dict:
    return {campo: caso[campo] for campo in ("id_caso", "id_paciente", "id_seguimiento")}


async def evaluar(casos: list[dict], modelo: str | None, timeout: float) -> dict:
    filas = []
    for esperado in casos:
        ejecucion = await investigar_caso(
            _caso_para_agente(esperado), modelo=modelo, tiempo_limite=timeout
        )
        reporte = ejecucion.get("reporte") or {}
        conclusion = reporte.get("conclusion")
        filas.append(
            {
                "id_caso": esperado["id_caso"],
                "dificultad": esperado["dificultad"],
                "esperado": esperado["situacion_esperada"],
                "obtenido": conclusion,
                "acierto": ejecucion["estado"] == "ok" and conclusion == esperado["situacion_esperada"],
                "estado": ejecucion["estado"],
                "herramientas": [x["herramienta"] for x in ejecucion["auditoria"]["herramientas"]],
                "tokens_entrada": ejecucion["auditoria"]["tokens_entrada"],
                "tokens_salida": ejecucion["auditoria"]["tokens_salida"],
                "latencia_ms": ejecucion["auditoria"]["latencia_ms"],
                "error": ejecucion["error"],
            }
        )
        if ejecucion["estado"] == "error_ejecucion":
            break
    latencias = [f["latencia_ms"] for f in filas]
    entradas = [f["tokens_entrada"] for f in filas if f["tokens_entrada"] is not None]
    salidas = [f["tokens_salida"] for f in filas if f["tokens_salida"] is not None]
    return {
        "tipo_ejecucion": "Gemini real mediante Google ADK",
        "generado_utc": datetime.now(timezone.utc).isoformat(),
        "modelo": modelo or "gemini-2.5-flash",
        "google_adk": version("google-adk"),
        "instrucciones_sha256": hashlib.sha256(INSTRUCCIONES.encode("utf-8")).hexdigest(),
        "casos_planeados": len(casos),
        "casos_ejecutados": len(filas),
        "casos_no_ejecutados": len(casos) - len(filas),
        "aciertos": sum(f["acierto"] for f in filas),
        "estados": dict(Counter(f["estado"] for f in filas)),
        "tokens_entrada_total": sum(entradas) if entradas else None,
        "tokens_salida_total": sum(salidas) if salidas else None,
        "latencia_promedio_ms": round(statistics.mean(latencias)) if latencias else None,
        "resultados": filas,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Corre los 15 casos reales del Agente 1")
    parser.add_argument("--salida", required=True, help="Archivo JSON nuevo; nunca se sobrescribe")
    parser.add_argument("--modelo")
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--caso", action="append", dest="ids", help="Limita a uno o varios ids")
    args = parser.parse_args()
    destino = Path(args.salida)
    if destino.exists():
        parser.error(f"No se sobrescribe {destino}")

    load_dotenv(RAIZ / "agente_seguimiento" / ".env", override=False)
    casos = cargar_casos_evaluador()
    if args.ids:
        casos = [c for c in casos if c["id_caso"] in set(args.ids)]
    informe = asyncio.run(evaluar(casos, args.modelo, args.timeout))
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(informe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(informe, ensure_ascii=False, indent=2))
    return 0 if informe["casos_ejecutados"] == informe["casos_planeados"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
