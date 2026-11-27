"""Contrato JSON compartido por el agente y la comprobación local, sin ADK."""

import json

from .manual import MANUAL

IDENTIFICADORES = ("id_caso", "id_paciente", "id_seguimiento")
DECISIONES = {"proponer_tarea", "cerrar_sin_pendiente", "revision_humana"}


def cargar_json(texto):
    """Rechaza JSON ambiguo (claves repetidas) y constantes ajenas al estándar."""
    def objeto(pares):
        resultado = {}
        for clave, valor in pares:
            if clave in resultado:
                raise ValueError("El JSON contiene campos duplicados")
            resultado[clave] = valor
        return resultado

    def constante_invalida(_):
        raise ValueError("El JSON contiene una constante no válida")

    return json.loads(texto, object_pairs_hook=objeto, parse_constant=constante_invalida)


def _texto(valor, campo):
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"{campo} debe ser texto no vacío")


def _campos(objeto, requeridos, nombre, exactos=False):
    if not isinstance(objeto, dict):
        raise ValueError(f"{nombre} debe ser un objeto JSON")
    faltantes = set(requeridos) - objeto.keys()
    if faltantes:
        raise ValueError(f"Faltan campos en {nombre}: {', '.join(sorted(faltantes))}")
    if exactos and objeto.keys() - set(requeridos):
        raise ValueError(f"Hay campos no permitidos en {nombre}")


def validar_reporte(reporte):
    """Valida el reporte de Ariadna antes de consultar al modelo."""
    _campos(reporte, (*IDENTIFICADORES, "conclusion", "evidencia", "datos_faltantes"), "reporte")
    for campo in (*IDENTIFICADORES, "conclusion"):
        _texto(reporte[campo], campo)
    if not isinstance(reporte["evidencia"], list):
        raise ValueError("evidencia debe ser una lista")
    vistos = set()
    for evidencia in reporte["evidencia"]:
        _campos(evidencia, ("id", "detalle"), "evidencia")
        _texto(evidencia["id"], "evidencia.id")
        _texto(evidencia["detalle"], "evidencia.detalle")
        if evidencia["id"] in vistos:
            raise ValueError("Identificadores duplicados en evidencia del reporte")
        vistos.add(evidencia["id"])
    if not isinstance(reporte["datos_faltantes"], list):
        raise ValueError("datos_faltantes debe ser una lista")
    for dato in reporte["datos_faltantes"]:
        _texto(dato, "datos_faltantes")


def validar(reporte, propuesta):
    """Comprueba estructura y trazabilidad; no evalúa el sentido de la decisión."""
    validar_reporte(reporte)
    _campos(propuesta, (*IDENTIFICADORES, "decision", "accion_propuesta", "motivo",
                       "evidencia", "referencias"), "propuesta", exactos=True)
    for campo in IDENTIFICADORES:
        _texto(propuesta[campo], campo)
        if reporte[campo] != propuesta[campo]:
            raise ValueError(f"Identificador distinto: {campo}")
    decision = propuesta["decision"]
    if not isinstance(decision, str) or decision not in DECISIONES:
        raise ValueError("Decisión desconocida")
    if decision == "proponer_tarea":
        _texto(propuesta["accion_propuesta"], "accion_propuesta")
    elif propuesta["accion_propuesta"] is not None:
        raise ValueError("Esta decisión requiere accion_propuesta igual a null")
    _texto(propuesta["motivo"], "motivo")
    for campo, permitidos in [
        ("referencias", {f["id"] for f in MANUAL["fragmentos"]}),
        ("evidencia", {e["id"] for e in reporte["evidencia"]}),
    ]:
        valores = propuesta[campo]
        if not isinstance(valores, list):
            raise ValueError(f"{campo} debe ser una lista")
        if any(not isinstance(v, str) or v not in permitidos for v in valores):
            raise ValueError(f"Identificadores inválidos en {campo}")
        if len(valores) != len(set(valores)):
            raise ValueError(f"Identificadores duplicados en {campo}")
        if decision != "revision_humana" and not valores:
            raise ValueError(f"Falta sustento en {campo}")
