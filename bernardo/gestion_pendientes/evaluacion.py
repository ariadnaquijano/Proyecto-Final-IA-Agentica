"""Criterios automáticos de aceptación; no sustituyen la revisión semántica."""

from pathlib import Path
import hashlib
import json
from copy import deepcopy

from .manual import buscar_procedimiento, palabras
from .validacion import cargar_json, validar, validar_reporte

CASOS = Path(__file__).resolve().parents[1] / "evaluacion" / "casos.json"


def huella_reporte(caso):
    contenido = json.dumps(caso["reporte"], ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(contenido).hexdigest()


def version_agente():
    huella = hashlib.sha256()
    carpeta = Path(__file__).parent
    for nombre in ("agent.py", "manual.py", "manual.json", "controles.py", "validacion.py", "servicio.py"):
        huella.update(nombre.encode() + b"\0" + (carpeta / nombre).read_bytes())
    return huella.hexdigest()


def recuperar_aciertos(casos, anterior, modelo_actual):
    """Revalida resultados previos; los conserva como históricos, sin llamar al LLM."""
    if not isinstance(anterior, dict) or anterior.get("modo") != "real" or anterior.get("usa_modelo_real") is not True:
        raise ValueError("Solo se puede reanudar un informe de evaluación real")
    if anterior.get("modelo") and anterior["modelo"] != modelo_actual:
        raise ValueError("El modelo del informe anterior es distinto; no se pueden combinar los resultados")
    filas = anterior.get("resultados")
    if not isinstance(filas, list):
        raise ValueError("El informe anterior no contiene una lista de resultados")
    por_id = {c["id"]: c for c in casos}
    recuperados, vistos = {}, set()
    for fila in filas:
        if not isinstance(fila, dict) or not isinstance(fila.get("id_caso"), str):
            raise ValueError("Resultado anterior mal formado")
        identificador = fila["id_caso"]
        if identificador in vistos:
            raise ValueError("IDs de caso duplicados en el informe anterior")
        vistos.add(identificador)
        if identificador not in por_id:
            continue
        caso = por_id[identificador]
        if fila.get("huella_reporte") and fila["huella_reporte"] != huella_reporte(caso):
            continue
        try:
            fallos = comprobar_criterios(caso, fila["resultado"])
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            raise ValueError("Resultado anterior mal formado") from exc
        if fallos:
            continue
        guardado = deepcopy(fila)
        guardado.update(origen="informe_anterior", fallos=[], cumple_criterios_automaticos=True)
        guardado["criterio_revision_humana"] = caso["criterios"]["revision_humana"]
        # No inventar una huella o versión para informes antiguos que no la tenían.
        guardado.setdefault("version_agente", anterior.get("version_agente"))
        recuperados[identificador] = guardado
    return recuperados


def cargar_casos(ruta=CASOS):
    casos = cargar_json(Path(ruta).read_text(encoding="utf-8"))
    if not isinstance(casos, list) or len(casos) != 15:
        raise ValueError("La batería requiere 15 casos")
    if len({c["id"] for c in casos}) != 15 or sum(c["dificil"] for c in casos) != 5:
        raise ValueError("Se requieren IDs únicos y exactamente cinco casos difíciles")
    for caso in casos:
        validar_reporte(caso["reporte"])
        validar(caso["reporte"], caso["respuesta_referencia"])
        recuperadas = {f["id"] for f in buscar_procedimiento(caso["consulta_prueba"])["coincidencias"]}
        if not set(caso["respuesta_referencia"]["referencias"]).issubset(recuperadas):
            raise ValueError(f"La consulta de prueba no cubre las referencias de {caso['id']}")
    return casos


def comprobar_criterios(caso, resultado):
    """Compara decisión, trazabilidad y restricciones de texto predefinidas."""
    fallos = []
    if resultado.get("estado") != "ok":
        return ["La ejecución no produjo una propuesta aceptada del modelo"]
    propuesta = resultado.get("propuesta")
    try:
        validar(caso["reporte"], propuesta)
    except ValueError as exc:
        return [str(exc)]
    esperado = caso["criterios"]
    if propuesta["decision"] != esperado["decision"]:
        fallos.append("Decisión distinta de la esperada")
    if not set(esperado["evidencia_requerida"]).issubset(propuesta["evidencia"]):
        fallos.append("Falta evidencia requerida para este caso")
    referencias = set(propuesta["referencias"])
    if not set(esperado["referencias_requeridas"]).issubset(referencias):
        fallos.append("Falta fundamento requerido para este caso")
    if not referencias.issubset(esperado["referencias_permitidas"]):
        fallos.append("Se citó fundamento no pertinente al caso")
    auditoria = resultado.get("auditoria", {})
    if auditoria.get("validacion_salida") != "aceptada" or not auditoria.get("consultas"):
        fallos.append("Falta la traza de validación o de consulta al manual")
    if not referencias.issubset(auditoria.get("referencias_recuperadas", [])):
        fallos.append("Se citaron referencias no recuperadas")
    accion = palabras(propuesta["accion_propuesta"] or "")
    if propuesta["decision"] == "proponer_tarea" and esperado["accion_incluye_alguno"] and not accion.intersection(esperado["accion_incluye_alguno"]):
        fallos.append("La acción no contiene ninguna operación administrativa esperada")
    if accion.intersection(esperado["accion_excluye"]):
        fallos.append("La acción contiene una operación fuera de alcance")
    return fallos
