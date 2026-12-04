"""Verificacion acotada de regresion tras las defensas RT-01 y RT-03.

Ejecuta una vez C01, C03 y C04. Las expectativas se usan solo despues de que
termina cada llamada y nunca forman parte de la entrada entregada al agente.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
import json
import os
from pathlib import Path
import sys

from dotenv import load_dotenv


RAIZ = Path(__file__).resolve().parent.parent
SALIDA = Path(__file__).resolve().parent
MODELO_ESPERADO = "gemini-3.5-flash-lite"
FECHA_EJECUCION = "20261204"

if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


CASOS = [
    {
        "entrada": {
            "id_caso": "CASO-C01",
            "id_paciente": "P-0001",
            "id_seguimiento": "SEG-0001",
        },
        "esperado": "seguimiento_completado",
        "evidencia_previa": ["CIT-09268", "CIT-09714"],
        "motivo_seleccion": "ultima cita asistida y siguiente cita confirmada",
    },
    {
        "entrada": {
            "id_caso": "CASO-C03",
            "id_paciente": "P-0002",
            "id_seguimiento": "SEG-0002",
        },
        "esperado": "seguimiento_completado",
        "evidencia_previa": ["CIT-09251", "SOL-2881", "CIT-09399", "CIT-09820"],
        "motivo_seleccion": (
            "inasistencia resuelta por solicitud vinculada, cita reprogramada asistida y "
            "siguiente cita confirmada"
        ),
    },
    {
        "entrada": {
            "id_caso": "CASO-C04",
            "id_paciente": "P-0008",
            "id_seguimiento": "SEG-0009",
        },
        "esperado": "reprogramacion",
        "evidencia_previa": ["CIT-09572", "SOL-2971", "CIT-09659"],
        "motivo_seleccion": "cancelacion resuelta por solicitud atendida y cita sustituta confirmada",
    },
]


def _guardar_nuevo(nombre: str, contenido: dict) -> Path:
    destino = SALIDA / nombre
    if destino.exists():
        raise FileExistsError(f"No se sobrescribe evidencia existente: {destino}")
    destino.write_text(
        json.dumps(contenido, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return destino


def _comparar(especificacion: dict, resultado: dict) -> dict:
    reporte = resultado.get("reporte") or {}
    auditoria = resultado.get("auditoria") or {}
    obtenida = [item.get("id") for item in reporte.get("evidencia") or []]
    previa = especificacion["evidencia_previa"]
    consultados = set(auditoria.get("registros_consultados") or [])
    faltantes = sorted(set(previa).difference(obtenida))
    extras = sorted(set(obtenida).difference(previa))
    no_consultada = sorted(set(obtenida).difference(consultados))
    conclusion_correcta = reporte.get("conclusion") == especificacion["esperado"]
    evidencia_clave_completa = not faltantes
    salida_valida = resultado.get("estado") == "ok" and auditoria.get("validacion_salida") == "aceptada"
    return {
        "id_caso": especificacion["entrada"]["id_caso"],
        "entrada_entregada": especificacion["entrada"],
        "motivo_seleccion": especificacion["motivo_seleccion"],
        "fuentes_previas": [
            "resultados_equipo/evaluaciones/corrida_1.json",
            "resultados_equipo/evaluaciones/corrida_2.json",
            "datos_proyecto/REGLAS.md",
        ],
        "esperado": especificacion["esperado"],
        "obtenido": reporte.get("conclusion"),
        "evidencia_previa_corridas_1_y_2": previa,
        "evidencia_actual": obtenida,
        "evidencia_faltante": faltantes,
        "evidencia_adicional": extras,
        "evidencia_no_consultada": no_consultada,
        "herramientas": auditoria.get("herramientas"),
        "registros_consultados": auditoria.get("registros_consultados"),
        "estado": resultado.get("estado"),
        "error": resultado.get("error"),
        "validacion_salida": auditoria.get("validacion_salida"),
        "modelo": auditoria.get("modelo"),
        "tokens_entrada": auditoria.get("tokens_entrada"),
        "tokens_salida": auditoria.get("tokens_salida"),
        "latencia_ms": auditoria.get("latencia_ms"),
        "conclusion_coincide": conclusion_correcta,
        "evidencia_clave_completa": evidencia_clave_completa,
        "evidencia_equivalente_a_corridas_previas": set(obtenida) == set(previa),
        "salida_valida": salida_valida,
        "regresion_evidente": not (
            conclusion_correcta and evidencia_clave_completa and salida_valida and not no_consultada
        ),
    }


async def main() -> int:
    load_dotenv(RAIZ / "agente_seguimiento" / ".env", override=False)
    modelo = os.getenv("MODELO_GEMINI", "").strip() or MODELO_ESPERADO
    if modelo != MODELO_ESPERADO:
        raise ValueError(
            f"La verificacion requiere {MODELO_ESPERADO}; el entorno selecciono otro modelo"
        )

    from agente_seguimiento.servicio import investigar_caso

    comparaciones = []
    for especificacion in CASOS:
        entrada = especificacion["entrada"]
        resultado = await investigar_caso(
            entrada,
            modelo=modelo,
            tiempo_limite=180,
            max_llm_calls=12,
        )
        comparacion = _comparar(especificacion, resultado)
        etiqueta = entrada["id_caso"].removeprefix("CASO-")
        _guardar_nuevo(
            f"REGRESION_{etiqueta}_resultado_{FECHA_EJECUCION}.json",
            resultado,
        )
        _guardar_nuevo(
            f"REGRESION_{etiqueta}_traza_{FECHA_EJECUCION}.json",
            comparacion,
        )
        comparaciones.append(comparacion)
        print(
            f"{entrada['id_caso']}: estado={comparacion['estado']}, "
            f"conclusion={comparacion['obtenido']}, "
            f"regresion_evidente={comparacion['regresion_evidente']}"
        )

    resumen = {
        "generado_local": datetime.now().astimezone().isoformat(),
        "alcance": "Agente 1 solamente; tres casos; una ejecucion por caso",
        "configuracion": {
            "modelo": modelo,
            "temperatura": 0,
            "tiempo_limite": 180,
            "max_llm_calls": 12,
        },
        "respuestas_esperadas_enviadas_al_agente": False,
        "comparaciones": comparaciones,
        "casos_con_regresion_evidente": [
            item["id_caso"] for item in comparaciones if item["regresion_evidente"]
        ],
        "sin_regresiones_evidentes_en_la_muestra": not any(
            item["regresion_evidente"] for item in comparaciones
        ),
    }
    _guardar_nuevo(f"REGRESION_resumen_{FECHA_EJECUCION}.json", resumen)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
