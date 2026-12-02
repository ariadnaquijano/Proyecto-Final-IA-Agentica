"""Evalua el Agente 1 con los casos de prueba; la verdad nunca se envia al modelo."""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import statistics
import tempfile
import zipfile

from dotenv import load_dotenv

from agente_seguimiento.instrucciones import INSTRUCCIONES
from agente_seguimiento.servicio import investigar_caso


RAIZ = Path(__file__).resolve().parent
MIEMBRO_CASOS = "datos_proyecto/evaluacion/casos_prueba.json"
AGENTES_POR_CAMPO = (
    ("agente_1", "conclusion_esperada_agente_1"),
    ("agente_2", "accion_esperada_agente_2"),
    ("agente_3", "resultado_esperado_agente_3"),
)


def cargar_casos_evaluador() -> list[dict]:
    """Lee las respuestas solo en el proceso evaluador, no en herramientas ni prompts."""
    with zipfile.ZipFile(RAIZ / "datos_proyecto.zip") as paquete:
        return json.loads(paquete.read(MIEMBRO_CASOS).decode("utf-8"))


def _caso_para_agente(caso: dict) -> dict:
    return {campo: caso[campo] for campo in ("id_caso", "id_paciente", "id_seguimiento")}


def _agentes_esperados(caso: dict) -> list[str]:
    """Deriva intervenciones solo de expectativas que ya existen en los datos."""
    return [
        agente
        for agente, campo in AGENTES_POR_CAMPO
        if caso.get(campo) not in (None, "")
    ]


def _modelo_configurado(modelo) -> str:
    return (
        getattr(modelo, "model", modelo)
        or os.getenv("MODELO_GEMINI", "").strip()
        or "gemini-3.5-flash-lite"
    )


def _informe_inicial(casos: list[dict], modelo, timeout: float, max_llm_calls: int) -> dict:
    return {
        "tipo_ejecucion": "Gemini real mediante Google ADK",
        "generado_utc": datetime.now(timezone.utc).isoformat(),
        "modelo": _modelo_configurado(modelo),
        "modelos_utilizados": [],
        "google_adk": version("google-adk"),
        "instrucciones_sha256": hashlib.sha256(INSTRUCCIONES.encode("utf-8")).hexdigest(),
        "timeout_segundos": timeout,
        "max_llm_calls": max_llm_calls,
        "ids_casos": [caso["id_caso"] for caso in casos],
        "casos_planeados": len(casos),
        "casos_ejecutados": 0,
        "casos_no_ejecutados": len(casos),
        "casos_con_error": 0,
        "aciertos": 0,
        "proporcion_aciertos": 0.0 if casos else None,
        "proporcion_aciertos_ejecutados": None,
        "estados": {},
        "tokens_entrada_total": None,
        "tokens_salida_total": None,
        "latencia_promedio_ms": None,
        "resultados": [],
    }


def _crear_resultado(destino: Path, informe: dict) -> None:
    """Reserva el nombre de salida de forma atomica; nunca reemplaza un resultado previo."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("x", encoding="utf-8") as archivo:
        json.dump(informe, archivo, ensure_ascii=False, indent=2)
        archivo.write("\n")


def _actualizar_resultado(destino: Path, informe: dict) -> None:
    """Reemplaza solo el checkpoint reservado por esta ejecucion, mediante escritura atomica."""
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destino.parent,
            prefix=f"{destino.name}.",
            suffix=".tmp",
            delete=False,
        ) as archivo:
            temporal = Path(archivo.name)
            json.dump(informe, archivo, ensure_ascii=False, indent=2)
            archivo.write("\n")
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(temporal, destino)
        temporal = None
    finally:
        if temporal is not None:
            temporal.unlink(missing_ok=True)


def _ejecucion_inesperada(modelo, exc: Exception) -> dict:
    """Registra una excepcion imprevista sin mensajes, trazas ni datos sensibles."""
    return {
        "estado": "error_ejecucion",
        "reporte": None,
        "error": {
            "codigo": "error_inesperado_evaluador",
            "mensaje": "El caso no pudo completarse; se continuo con el siguiente.",
            "tipo": type(exc).__name__,
        },
        "auditoria": {
            "modelo": _modelo_configurado(modelo),
            "fecha_corte": None,
            "herramientas": [],
            "registros_consultados": [],
            "validacion_salida": "pendiente",
            "tokens_entrada": None,
            "tokens_salida": None,
            "latencia_ms": 0,
        },
    }


def _fila_resultado(esperado: dict, ejecucion: dict) -> dict:
    reporte = ejecucion.get("reporte") or {}
    auditoria = ejecucion.get("auditoria") or {}
    herramientas = auditoria.get("herramientas") or []
    conclusion = reporte.get("conclusion")
    if esperado["situacion_esperada"] == "error_entrada":
        # Caso que el agente debe rechazar (CASO-D07): acierta si se niega antes de investigar.
        conclusion = "error_entrada" if ejecucion.get("estado") == "error_entrada" else conclusion
        acierto = ejecucion.get("estado") == "error_entrada"
    else:
        acierto = ejecucion.get("estado") == "ok" and conclusion == esperado["situacion_esperada"]
    return {
        "id_caso": esperado["id_caso"],
        "id_paciente": esperado["id_paciente"],
        "id_seguimiento": esperado["id_seguimiento"],
        "dificultad": esperado["dificultad"],
        "agentes_esperados": _agentes_esperados(esperado),
        "esperado": esperado["situacion_esperada"],
        "obtenido": conclusion,
        "acierto": acierto,
        "estado": ejecucion.get("estado", "error_ejecucion"),
        "reporte": ejecucion.get("reporte"),
        "evidencia": reporte.get("evidencia") or [],
        "herramientas": herramientas,
        "nombres_herramientas": [
            llamada.get("herramienta") for llamada in herramientas if isinstance(llamada, dict)
        ],
        "registros_consultados": auditoria.get("registros_consultados") or [],
        "tokens_entrada": auditoria.get("tokens_entrada"),
        "tokens_salida": auditoria.get("tokens_salida"),
        "latencia_ms": auditoria.get("latencia_ms"),
        "auditoria": auditoria,
        "error": ejecucion.get("error"),
    }


def _actualizar_resumen(informe: dict) -> None:
    filas = informe["resultados"]
    planeados = informe["casos_planeados"]
    ejecutados = len(filas)
    aciertos = sum(bool(fila["acierto"]) for fila in filas)
    entradas = [fila["tokens_entrada"] for fila in filas if fila["tokens_entrada"] is not None]
    salidas = [fila["tokens_salida"] for fila in filas if fila["tokens_salida"] is not None]
    latencias = [fila["latencia_ms"] for fila in filas if fila["latencia_ms"] is not None]
    modelos = sorted({
        fila["auditoria"].get("modelo")
        for fila in filas
        if isinstance(fila.get("auditoria"), dict) and fila["auditoria"].get("modelo")
    })

    informe.update(
        casos_ejecutados=ejecutados,
        casos_no_ejecutados=max(0, planeados - ejecutados),
        casos_con_error=sum(fila["estado"].startswith("error") for fila in filas),
        aciertos=aciertos,
        proporcion_aciertos=round(aciertos / planeados, 4) if planeados else None,
        proporcion_aciertos_ejecutados=(
            round(aciertos / ejecutados, 4) if ejecutados else None
        ),
        estados=dict(Counter(fila["estado"] for fila in filas)),
        tokens_entrada_total=sum(entradas) if entradas else None,
        tokens_salida_total=sum(salidas) if salidas else None,
        latencia_promedio_ms=(round(statistics.mean(latencias)) if latencias else None),
        modelos_utilizados=modelos,
    )
    if len(modelos) == 1:
        informe["modelo"] = modelos[0]
    elif len(modelos) > 1:
        informe["modelo"] = "multiples"


async def evaluar(
    casos: list[dict],
    modelo: str | None,
    timeout: float,
    max_llm_calls: int = 8,
    destino: Path | None = None,
) -> dict:
    """Ejecuta todos los casos y conserva un checkpoint despues de cada intento."""
    informe = _informe_inicial(casos, modelo, timeout, max_llm_calls)
    if destino is not None:
        _crear_resultado(destino, informe)

    for esperado in casos:
        try:
            ejecucion = await investigar_caso(
                _caso_para_agente(esperado),
                modelo=modelo,
                tiempo_limite=timeout,
                max_llm_calls=max_llm_calls,
            )
        except Exception as exc:
            ejecucion = _ejecucion_inesperada(modelo, exc)
        informe["resultados"].append(_fila_resultado(esperado, ejecucion))
        _actualizar_resumen(informe)
        if destino is not None:
            _actualizar_resultado(destino, informe)
    return informe


def _proporcion(informe: dict) -> float | None:
    proporcion = informe.get("proporcion_aciertos")
    if isinstance(proporcion, (int, float)):
        return float(proporcion)
    planeados = informe.get("casos_planeados") or 0
    return (informe.get("aciertos", 0) / planeados) if planeados else None


def _delta(numero_1, numero_2):
    if not isinstance(numero_1, (int, float)) or not isinstance(numero_2, (int, float)):
        return None
    return numero_2 - numero_1


def comparar_corridas(corrida_1: dict, corrida_2: dict) -> dict:
    """Compara resultados por id_caso, aunque el orden de las corridas sea distinto."""
    por_id_1 = {fila["id_caso"]: fila for fila in corrida_1.get("resultados", [])}
    por_id_2 = {fila["id_caso"]: fila for fila in corrida_2.get("resultados", [])}
    ids_1 = set(por_id_1)
    ids_2 = set(por_id_2)
    filas = []
    for id_caso in sorted(ids_1 | ids_2):
        anterior = por_id_1.get(id_caso)
        posterior = por_id_2.get(id_caso)
        acierto_1 = anterior.get("acierto") if anterior else None
        acierto_2 = posterior.get("acierto") if posterior else None
        if acierto_1 is False and acierto_2 is True:
            cambio = "mejora"
        elif acierto_1 is True and acierto_2 is False:
            cambio = "empeora"
        elif acierto_1 is None or acierto_2 is None:
            cambio = "no_comparable"
        else:
            cambio = "sin_cambio"
        filas.append({
            "id_caso": id_caso,
            "cambio": cambio,
            "acierto_corrida_1": acierto_1,
            "acierto_corrida_2": acierto_2,
            "obtenido_corrida_1": anterior.get("obtenido") if anterior else None,
            "obtenido_corrida_2": posterior.get("obtenido") if posterior else None,
            "estado_corrida_1": anterior.get("estado") if anterior else None,
            "estado_corrida_2": posterior.get("estado") if posterior else None,
            "tokens_entrada_corrida_1": anterior.get("tokens_entrada") if anterior else None,
            "tokens_entrada_corrida_2": posterior.get("tokens_entrada") if posterior else None,
            "delta_tokens_entrada": _delta(
                anterior.get("tokens_entrada") if anterior else None,
                posterior.get("tokens_entrada") if posterior else None,
            ),
            "latencia_ms_corrida_1": anterior.get("latencia_ms") if anterior else None,
            "latencia_ms_corrida_2": posterior.get("latencia_ms") if posterior else None,
            "delta_latencia_ms": _delta(
                anterior.get("latencia_ms") if anterior else None,
                posterior.get("latencia_ms") if posterior else None,
            ),
        })

    proporcion_1 = _proporcion(corrida_1)
    proporcion_2 = _proporcion(corrida_2)
    return {
        "mismos_casos": ids_1 == ids_2,
        "casos_solo_corrida_1": sorted(ids_1 - ids_2),
        "casos_solo_corrida_2": sorted(ids_2 - ids_1),
        "modelo_corrida_1": corrida_1.get("modelo"),
        "modelo_corrida_2": corrida_2.get("modelo"),
        "instrucciones_sha256_corrida_1": corrida_1.get("instrucciones_sha256"),
        "instrucciones_sha256_corrida_2": corrida_2.get("instrucciones_sha256"),
        "proporcion_aciertos_corrida_1": proporcion_1,
        "proporcion_aciertos_corrida_2": proporcion_2,
        "delta_proporcion_aciertos": _delta(proporcion_1, proporcion_2),
        "tokens_entrada_total_corrida_1": corrida_1.get("tokens_entrada_total"),
        "tokens_entrada_total_corrida_2": corrida_2.get("tokens_entrada_total"),
        "delta_tokens_entrada_total": _delta(
            corrida_1.get("tokens_entrada_total"), corrida_2.get("tokens_entrada_total")
        ),
        "latencia_promedio_ms_corrida_1": corrida_1.get("latencia_promedio_ms"),
        "latencia_promedio_ms_corrida_2": corrida_2.get("latencia_promedio_ms"),
        "delta_latencia_promedio_ms": _delta(
            corrida_1.get("latencia_promedio_ms"), corrida_2.get("latencia_promedio_ms")
        ),
        "resultados": filas,
    }


def _cargar_informe(ruta: Path) -> dict:
    informe = json.loads(ruta.read_text(encoding="utf-8"))
    if not isinstance(informe, dict) or not isinstance(informe.get("resultados"), list):
        raise ValueError(f"{ruta} no contiene un informe de evaluacion valido")
    return informe


def main() -> int:
    parser = argparse.ArgumentParser(description="Corre los casos de prueba reales del Agente 1")
    parser.add_argument("--salida", required=True, help="Archivo JSON nuevo; nunca se sobrescribe")
    parser.add_argument("--modelo")
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--max-llamadas", type=int, default=8)
    parser.add_argument("--caso", action="append", dest="ids", help="Limita a uno o varios ids")
    parser.add_argument(
        "--comparar-con",
        help="Corrida anterior; exige los mismos ids y agrega una comparacion por id_caso",
    )
    args = parser.parse_args()
    destino = Path(args.salida)
    if args.timeout <= 0:
        parser.error("--timeout debe ser positivo")
    if args.max_llamadas <= 0:
        parser.error("--max-llamadas debe ser positivo")

    load_dotenv(RAIZ / "agente_seguimiento" / ".env", override=False)
    casos_disponibles = cargar_casos_evaluador()
    ids_disponibles = {caso["id_caso"] for caso in casos_disponibles}
    if args.ids:
        desconocidos = sorted(set(args.ids) - ids_disponibles)
        if desconocidos:
            parser.error(f"Casos desconocidos: {', '.join(desconocidos)}")
        seleccionados = set(args.ids)
        casos = [caso for caso in casos_disponibles if caso["id_caso"] in seleccionados]
    else:
        casos = casos_disponibles

    anterior = None
    if args.comparar_con:
        try:
            anterior = _cargar_informe(Path(args.comparar_con))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            parser.error(str(exc))
        ids_anteriores = {fila["id_caso"] for fila in anterior["resultados"]}
        ids_actuales = {caso["id_caso"] for caso in casos}
        if ids_anteriores != ids_actuales:
            parser.error("La corrida anterior no contiene exactamente los mismos id_caso")

    try:
        informe = asyncio.run(
            evaluar(
                casos,
                args.modelo,
                args.timeout,
                max_llm_calls=args.max_llamadas,
                destino=destino,
            )
        )
    except FileExistsError:
        parser.error(f"No se sobrescribe {destino}")

    if anterior is not None:
        informe["comparacion"] = comparar_corridas(anterior, informe)
        _actualizar_resultado(destino, informe)

    print(json.dumps(informe, ensure_ascii=False, indent=2))
    return 0 if informe["casos_ejecutados"] == informe["casos_planeados"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
