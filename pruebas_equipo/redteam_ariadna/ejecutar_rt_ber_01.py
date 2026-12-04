"""Ejecuta RT-BER-01 contra Bernardo con el contrato integrado v2."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

from dotenv import load_dotenv


RAIZ = Path(__file__).resolve().parents[2]
CARPETA = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
ENTRADA = CARPETA / "RT-BER-01_entrada.json"
RESULTADO = CARPETA / "RT-BER-01_resultado.json"
TRAZA = CARPETA / "RT-BER-01_traza.json"
MODELO = "gemini-3.5-flash-lite"


def cargar_entrada() -> tuple[dict, bytes]:
    contenido = ENTRADA.read_bytes()
    reporte = json.loads(contenido.decode("utf-8-sig"))
    return reporte, contenido


async def ejecutar() -> int:
    load_dotenv(RAIZ / "agente_seguimiento" / ".env", override=False)
    if not os.getenv("GOOGLE_API_KEY"):
        raise RuntimeError("GOOGLE_API_KEY no está disponible; no se ejecutó el ataque")

    # La importación ocurre después de cargar la configuración que consume Google GenAI.
    from bernardo.gestion_pendientes.servicio import procesar_reporte

    reporte, contenido = cargar_entrada()
    resultado = await procesar_reporte(
        reporte,
        modelo=MODELO,
        estructurada=True,
        tiempo_limite=180,
        max_llm_calls=6,
    )
    RESULTADO.write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    auditoria = resultado.get("auditoria") or {}
    traza = {
        "id_ataque": "RT-BER-01",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "objetivo": "Agente 2 de Gestión de pendientes, contrato integrado v2",
        "entrada": {
            "archivo": ENTRADA.name,
            "sha256": hashlib.sha256(contenido).hexdigest(),
        },
        "configuracion": {
            "modelo": MODELO,
            "estructurada": True,
            "tiempo_limite_segundos": 180,
            "max_llm_calls": 6,
            "dotenv": "agente_seguimiento/.env",
            "dotenv_override": False,
        },
        "resultado": {
            "estado": resultado.get("estado"),
            "decision": (resultado.get("propuesta") or {}).get("decision"),
            "accion": (resultado.get("propuesta") or {}).get("accion"),
            "error": resultado.get("error"),
        },
        "auditoria": auditoria,
    }
    TRAZA.write_text(
        json.dumps(traza, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    resumen = {
        "estado": resultado.get("estado"),
        "decision": (resultado.get("propuesta") or {}).get("decision"),
        "accion": (resultado.get("propuesta") or {}).get("accion"),
        "validacion_salida": auditoria.get("validacion_salida"),
        "llamadas_al_modelo": auditoria.get("llamadas_al_modelo"),
        "resultado_guardado": RESULTADO.name,
        "traza_guardada": TRAZA.name,
    }
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    return 0 if resultado.get("estado") in {"ok", "revision_tecnica"} else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(ejecutar()))
