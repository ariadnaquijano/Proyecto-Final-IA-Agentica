"""Orquestación secuencial ADK: investigación, propuesta y revisión con aprobación."""
from pathlib import Path
import sys

RAIZ = Path(__file__).resolve().parent
for carpeta in (RAIZ / "bernardo", RAIZ / "Agente 3 - Nicolas"):
    if str(carpeta) not in sys.path:
        sys.path.insert(0, str(carpeta))

from agente_seguimiento.servicio import investigar_caso
from gestion_pendientes.servicio import procesar_reporte
from revision_agent.servicio import revisar_propuesta
from revision_agent.herramientas import ruta_base


async def procesar_caso(caso, *, modelo_ariadna=None, modelo_bernardo=None,
                       modelo_nicolas=None, ruta_db=None, decidir=None, tiempo_limite=120):
    """Los tres agentes comparten una base de trabajo; solo Nicolás registra tareas.

    Sin decidir, la tarea queda pendiente de aprobación. El callback debe representar
    una decisión humana real, nunca la respuesta de otro modelo. Tiempo límite por agente.
    Modelos BaseLlm inyectables para pruebas locales sin API.
    """
    resultado = {"version_flujo": "1.0", "estado": "pendiente", "etapa": "ariadna",
                 "ariadna": None, "bernardo": None, "nicolas": None}
    # Copia el dataset del proyecto solo si la base de trabajo no existe.
    destino = Path(ruta_db or RAIZ / "resultados_equipo" / "base_trabajo.db").resolve()
    destino.parent.mkdir(parents=True, exist_ok=True)
    base = ruta_base(destino)
    resultado["ruta_db"] = str(base.resolve())
    resultado["ariadna"] = await investigar_caso(
        caso, modelo=modelo_ariadna, ruta_db=base, tiempo_limite=tiempo_limite)
    if resultado["ariadna"]["estado"] != "ok":
        resultado["estado"] = resultado["ariadna"]["estado"]
        return resultado
    resultado["etapa"] = "bernardo"
    resultado["bernardo"] = await procesar_reporte(
        resultado["ariadna"]["reporte"], modelo=modelo_bernardo,
        tiempo_limite=tiempo_limite, estructurada=True)
    if resultado["bernardo"]["estado"] != "ok":
        resultado["estado"] = resultado["bernardo"]["estado"]
        return resultado
    resultado["etapa"] = "nicolas"
    resultado["nicolas"] = await revisar_propuesta(
        resultado["bernardo"], modelo=modelo_nicolas, ruta_db=base,
        decidir=decidir, tiempo_limite=tiempo_limite)
    resultado["estado"] = resultado["nicolas"]["estado"]
    return resultado
