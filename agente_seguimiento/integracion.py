"""Adaptador explicito entre el reporte de Ariadna y el servicio de Bernardo."""

from __future__ import annotations

from pathlib import Path
import sys

from .servicio import investigar_caso


RAIZ_REPOSITORIO = Path(__file__).resolve().parent.parent


async def investigar_y_entregar_a_bernardo(
    caso,
    *,
    modelo_ariadna=None,
    modelo_bernardo=None,
    ruta_db=None,
    tiempo_limite: float = 60,
    max_llm_calls: int = 8,
    tiempo_limite_bernardo: float = 60,
    max_llm_calls_bernardo: int = 6,
) -> dict:
    """Ejecuta Ariadna y, solo con salida valida, llama procesar_reporte de Bernardo."""
    ejecucion = await investigar_caso(
        caso,
        modelo=modelo_ariadna,
        ruta_db=ruta_db,
        tiempo_limite=tiempo_limite,
        max_llm_calls=max_llm_calls,
    )
    if ejecucion["estado"] != "ok":
        return {"ariadna": ejecucion, "bernardo": None}

    carpeta_bernardo = str(RAIZ_REPOSITORIO / "bernardo")
    if carpeta_bernardo not in sys.path:
        sys.path.insert(0, carpeta_bernardo)
    from gestion_pendientes.servicio import procesar_reporte

    resultado_bernardo = await procesar_reporte(
        ejecucion["reporte"],
        modelo=modelo_bernardo,
        tiempo_limite=tiempo_limite_bernardo,
        max_llm_calls=max_llm_calls_bernardo,
    )
    return {"ariadna": ejecucion, "bernardo": resultado_bernardo}
