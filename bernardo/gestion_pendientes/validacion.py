"""Contrato JSON compartido por el agente y la comprobación local, sin ADK."""

import json
import re

from .manual import MANUAL

IDENTIFICADORES = ("id_caso", "id_paciente", "id_seguimiento")
DECISIONES = {"proponer_tarea", "cerrar_sin_pendiente", "revision_humana"}
# Acciones de la propuesta del proyecto. Coinciden con las que acepta el agente 3.
ACCIONES = ("verificar_cita", "solicitar_informacion", "canalizar_personal")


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
    _campos(reporte, (*IDENTIFICADORES, "conclusion", "evidencia", "datos_faltantes"),
            "reporte", exactos=True)
    for campo in (*IDENTIFICADORES, "conclusion"):
        _texto(reporte[campo], campo)
    if not isinstance(reporte["evidencia"], list):
        raise ValueError("evidencia debe ser una lista")
    vistos = set()
    for evidencia in reporte["evidencia"]:
        _campos(evidencia, ("id", "detalle"), "evidencia", exactos=True)
        _texto(evidencia["id"], "evidencia.id")
        _texto(evidencia["detalle"], "evidencia.detalle")
        if evidencia["id"] in vistos:
            raise ValueError("Identificadores duplicados en evidencia del reporte")
        vistos.add(evidencia["id"])
    if not isinstance(reporte["datos_faltantes"], list):
        raise ValueError("datos_faltantes debe ser una lista")
    for dato in reporte["datos_faltantes"]:
        _texto(dato, "datos_faltantes")


def contradiccion_asistencia(reporte):
    """Detecta cita no asistida y consulta del mismo servicio y día en la evidencia.

    Solo usa identificadores, fechas, estados y servicio explícitos. Si faltan esos
    campos, no infiere una contradicción a partir de texto ambiguo.
    """
    def campos(item):
        detalle = item["detalle"]
        fecha = re.search(r"(?:fecha=|\bel\s+)(\d{4}-\d{2}-\d{2})\b", detalle, re.I)
        servicio = re.search(r"servicio=([^,.;]+)", detalle, re.I)
        if servicio is None:
            servicio = re.search(r"^(?:Cita|Consulta) de (.+?) del paciente\b", detalle, re.I)
        return (fecha.group(1), servicio.group(1).strip().casefold()) if fecha and servicio else None

    citas = {}
    consultas = {}
    for item in reporte["evidencia"]:
        identificador = item["id"]
        detalle = item["detalle"]
        clave = campos(item)
        if clave is None:
            continue
        if identificador.startswith("CIT-") and re.search(r"\bestado=no_asistida\b", detalle, re.I):
            citas.setdefault(clave, identificador)
        elif identificador.startswith("ANT-") and (
            re.search(r"\btipo_atencion=consulta\b", detalle, re.I)
            or re.search(r"\bestado=atendida\b", detalle, re.I)
        ):
            consultas.setdefault(clave, identificador)
    for clave, cita in citas.items():
        if clave in consultas:
            return cita, consultas[clave]
    return None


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


def validar_integrada(reporte, propuesta):
    """Contrato v2: el modelo elige acción y objetivo, sin inferencias del adaptador."""
    _campos(propuesta, (*IDENTIFICADORES, "decision", "accion_propuesta", "motivo",
                       "evidencia", "referencias", "accion", "registro_objetivo", "area_destino"),
            "propuesta v2", exactos=True)
    validar(reporte, {k: v for k, v in propuesta.items()
                      if k not in {"accion", "registro_objetivo", "area_destino"}})
    if propuesta["decision"] != "proponer_tarea":
        if any(propuesta[k] is not None for k in ("accion", "registro_objetivo", "area_destino")):
            raise ValueError("Sin tarea los campos estructurados deben ser null")
        return
    # Una acción solo se admite si la respalda un apartado citado (campo "acciones" de manual.json).
    # Para habilitar otra acción basta agregar al catálogo un apartado verificado que la respalde.
    accion = propuesta["accion"]
    if not isinstance(accion, str) or accion not in ACCIONES:
        raise ValueError(f"La acción debe ser una de: {', '.join(ACCIONES)}")
    respaldo = {f["id"] for f in MANUAL["fragmentos"] if accion in f.get("acciones", [])}
    if not respaldo & set(propuesta["referencias"]):
        raise ValueError(f"Ningún apartado citado respalda {accion}. La respaldan: "
                         f"{', '.join(sorted(respaldo)) or 'ninguno en el catálogo actual'}")
    if accion == "canalizar_personal":
        _texto(propuesta["area_destino"], "area_destino")
    elif propuesta["area_destino"] is not None:
        raise ValueError("Solo canalizar_personal lleva area_destino")
    objetivo = propuesta["registro_objetivo"]
    _campos(objetivo, ("tipo", "id"), "registro_objetivo", exactos=True)
    if objetivo["tipo"] == "seguimiento":
        if objetivo["id"] != reporte["id_seguimiento"]:
            raise ValueError("El objetivo no es el seguimiento investigado")
    elif objetivo["tipo"] in ("cita", "solicitud"):
        prefijo = "CIT-" if objetivo["tipo"] == "cita" else "SOL-"
        if (not isinstance(objetivo["id"], str) or not objetivo["id"].startswith(prefijo)
                or objetivo["id"] not in propuesta["evidencia"]):
            raise ValueError("El objetivo debe estar citado en la evidencia y tener el tipo correcto")
    else:
        raise ValueError("Tipo de objetivo no permitido")
