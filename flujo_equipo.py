"""Orquestación secuencial ADK: investigación, propuesta y revisión con aprobación."""
import json
import os
from pathlib import Path
import sqlite3
import sys

RAIZ = Path(__file__).resolve().parent
for carpeta in (RAIZ / "bernardo", RAIZ / "Agente 3 - Nicolas"):
    if str(carpeta) not in sys.path:
        sys.path.insert(0, str(carpeta))

from agente_seguimiento.servicio import investigar_caso
from gestion_pendientes.servicio import procesar_reporte
from revision import db as base_de_revision
from revision_agent.servicio import revisar_propuesta
from revision_agent.herramientas import ruta_base

MODELO_POR_DEFECTO = "gemini-3.5-flash-lite"
# El agente 1 tiene seis herramientas de lectura. Con su tope propio (8) un caso difícil, que las
# usa casi todas, se queda sin margen para responder.
LLAMADAS_AGENTE_1 = 12
AGENTES = {"ariadna": "1. Revisión de seguimiento", "bernardo": "2. Gestión de pendientes",
           "nicolas": "3. Revisión y automatización"}


def modelo_comun() -> str:
    """Modelo de los tres agentes cuando no se indica uno: MODELO_GEMINI o el valor del equipo."""
    return os.getenv("MODELO_GEMINI", "").strip() or MODELO_POR_DEFECTO


def resumen_de_etapa(etapa: str, r: dict) -> dict:
    """Lo esencial de lo que hizo un agente. Lo usan la consola y el agente coordinador."""
    a = r.get("auditoria") or {}
    resumen = {"agente": AGENTES[etapa], "estado": r.get("estado"), "modelo": a.get("modelo"),
               "tokens_entrada": a.get("tokens_entrada"), "tokens_salida": a.get("tokens_salida"),
               "latencia_ms": a.get("latencia_ms")}
    if r.get("error"):
        resumen["error"] = r["error"]
    if etapa == "ariadna":
        reporte = r.get("reporte") or {}
        resumen.update(herramientas=[h.get("herramienta") for h in a.get("herramientas", [])],
                       conclusion=reporte.get("conclusion"),
                       evidencia=[e.get("id") for e in reporte.get("evidencia", [])],
                       datos_faltantes=reporte.get("datos_faltantes", []))
    elif etapa == "bernardo":
        p = r.get("propuesta") or {}
        resumen.update(
            consultas_al_manual=[{"pregunta": c.get("pregunta"), "apartados": c.get("referencias", []),
                                  "busqueda": (c.get("busqueda") or {}).get("modo")}
                                 for c in a.get("consultas", [])],
            decision=p.get("decision"), accion=p.get("accion"), registro_objetivo=p.get("registro_objetivo"),
            area_destino=p.get("area_destino"), accion_propuesta=p.get("accion_propuesta"),
            motivo=p.get("motivo"), referencias=p.get("referencias", []))
    else:
        revision = r.get("revision") or {}
        resumen.update(herramientas=a.get("herramientas", []), veredicto=revision.get("veredicto"),
                       razones=revision.get("razones", []), advertencias=revision.get("advertencias", []),
                       errores=r.get("errores", []), observaciones=r.get("observaciones", []),
                       tarea=r.get("tarea"), espera_decision_ms=a.get("espera_decision_ms"),
                       aprobacion_pedida_por=a.get("aprobacion_pedida_por"),
                       decision_aplicada_por=a.get("decision_aplicada_por"))
    return resumen


def _anotar_detencion(base, caso, etapa, r) -> bool:
    """Deja en la bitácora de la base compartida que el caso no llegó a revisión y por qué.

    Sin esto, un caso detenido en los agentes 1 o 2 solo existe en el informe JSON de esa corrida.
    """
    try:
        if isinstance(caso, str):
            caso = json.loads(caso)
        id_caso = caso.get("id_caso") if isinstance(caso, dict) else None
    except ValueError:
        id_caso = None
    error = r.get("error") or {}
    detalle = f"{r.get('estado')}: {error.get('codigo', 'sin código')}. {error.get('mensaje', '')}".strip()
    try:
        conn = base_de_revision.conectar(base)
        try:
            base_de_revision.anotar(conn, id_caso if isinstance(id_caso, str) else None,
                                    f"cadena_detenida:{etapa}", detalle, AGENTES[etapa])
        finally:
            conn.close()
        return True
    except sqlite3.Error:
        return False


async def procesar_caso(caso, *, modelo_ariadna=None, modelo_bernardo=None,
                       modelo_nicolas=None, ruta_db=None, decidir=None, tiempo_limite=120,
                       avisar=None):
    """Los tres agentes comparten una base de trabajo; solo Nicolás registra tareas.

    Sin decidir, la tarea queda pendiente de aprobación. El callback debe representar
    una decisión humana real, nunca la respuesta de otro modelo. Tiempo límite por agente;
    la espera de la decisión no cuenta. Modelos BaseLlm inyectables para pruebas locales sin API.
    `avisar(etapa, resultado_de_la_etapa)` se llama al terminar cada agente, para mostrar su trabajo.
    """
    resultado = {"version_flujo": "1.1", "estado": "pendiente", "etapa": "ariadna",
                 "ariadna": None, "bernardo": None, "nicolas": None}
    # Sin un modelo por agente, los tres usan el mismo: las mediciones son comparables.
    comun = modelo_comun()
    modelo_ariadna, modelo_bernardo, modelo_nicolas = (
        m if m is not None else comun for m in (modelo_ariadna, modelo_bernardo, modelo_nicolas))

    def termino(etapa):
        if avisar is not None:
            try:
                avisar(etapa, resultado[etapa])
            except Exception:   # mostrar el avance nunca debe detener la cadena
                pass

    def detener(etapa):
        resultado["estado"] = resultado[etapa]["estado"]
        resultado["registrado_en_bitacora"] = _anotar_detencion(base, caso, etapa, resultado[etapa])
        return resultado

    # Copia el dataset del proyecto solo si la base de trabajo no existe.
    destino = Path(ruta_db or RAIZ / "resultados_equipo" / "base_trabajo.db").resolve()
    destino.parent.mkdir(parents=True, exist_ok=True)
    base = ruta_base(destino)
    resultado["ruta_db"] = str(base.resolve())
    resultado["ariadna"] = await investigar_caso(
        caso, modelo=modelo_ariadna, ruta_db=base, tiempo_limite=tiempo_limite,
        max_llm_calls=LLAMADAS_AGENTE_1)
    termino("ariadna")
    if resultado["ariadna"]["estado"] != "ok":
        return detener("ariadna")
    resultado["etapa"] = "bernardo"
    resultado["bernardo"] = await procesar_reporte(
        resultado["ariadna"]["reporte"], modelo=modelo_bernardo,
        tiempo_limite=tiempo_limite, estructurada=True)
    termino("bernardo")
    if resultado["bernardo"]["estado"] != "ok":
        return detener("bernardo")
    resultado["etapa"] = "nicolas"
    resultado["nicolas"] = await revisar_propuesta(
        resultado["bernardo"], modelo=modelo_nicolas, ruta_db=base,
        decidir=decidir, tiempo_limite=tiempo_limite)
    termino("nicolas")
    resultado["estado"] = resultado["nicolas"]["estado"]
    return resultado
