"""Traduce la salida del agente 2 (Bernardo, contrato v1) al caso que revisa este agente.

No usa ningún modelo. Cambia nombres y formas; el sentido de la propuesta no cambia:

- decision: "cerrar_sin_pendiente" pasa a "cerrar_sin_tarea"; "revision_humana" se conserva.
- evidencia: la lista de ids pasa a {"tipo", "id"}; el tipo sale del prefijo (CIT-, SOL-, ANT-).
- referencias: los ids de fragmentos del manual pasan a "referencia_manual".
- accion_propuesta (texto libre) se conserva como "descripcion_accion".

Las propuestas de tarea necesitan accion y registro_objetivo explícitos. El contrato v1
original no los incluye: el integrador debe resolverlos antes de entregar la propuesta.
Sin ambos campos se devuelve NoEsPropuesta, sin inventar una acción ni su objetivo.

Acepta el sobre completo ({"version_contrato", "estado", "propuesta", ...}), que es lo más
seguro porque permite revisar la versión y el estado, o solo la propuesta. Un caso que ya viene
en el formato propio (los casos de prueba) pasa sin cambios.
"""

import json
import os
from pathlib import Path


RAIZ_AGENTE = Path(__file__).resolve().parent.parent
VERSION_CONTRATO = "1.0"
DECISION = {"proponer_tarea": "proponer_tarea", "cerrar_sin_pendiente": "cerrar_sin_tarea",
            "revision_humana": "revision_humana"}
TIPO_POR_PREFIJO = {"CIT-": "cita", "SOL-": "solicitud", "ANT-": "antecedente"}
CAMPOS_BERNARDO = {"accion_propuesta", "referencias"}


class NoEsPropuesta(ValueError):
    """La entrada no trae una propuesta que se pueda revisar (p. ej. el sobre no terminó en "ok")."""


def es_de_bernardo(datos) -> bool:
    return isinstance(datos, dict) and ("propuesta" in datos or bool(CAMPOS_BERNARDO & datos.keys()))


def _manual():
    """Catálogo de fragmentos del manual que usa Bernardo, si está en el repositorio."""
    ruta = Path(os.getenv("MANUAL_BERNARDO")
                or RAIZ_AGENTE.parent / "bernardo" / "gestion_pendientes" / "manual.json")
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _ubicacion(fragmento, manual) -> str:
    """Dónde está el apartado en el manual: procedimiento, política o actividad, y hoja."""
    partes = []
    procedimiento = fragmento.get("procedimiento") or manual.get("procedimiento")
    if procedimiento:
        partes.append(f"procedimiento {procedimiento}")
    for campo, nombre in (("politica", "política"), ("actividad", "actividad"), ("glosario", "glosario")):
        if campo in fragmento:
            partes.append(f"{nombre} {fragmento[campo]}")
            break
    if fragmento.get("hoja"):
        partes.append(f"hoja {fragmento['hoja']}")
    return ", ".join(partes)


def _referencia_manual(referencias):
    if not isinstance(referencias, list) or not referencias:
        return None
    manual = _manual() or {}
    fragmentos = {f.get("id"): f for f in manual.get("fragmentos", []) if isinstance(f, dict)}
    partes, notas, todas_del_catalogo = [], [], True
    for ref in referencias:
        f = fragmentos.get(ref) if isinstance(ref, str) else None
        todas_del_catalogo = todas_del_catalogo and f is not None
        ubicacion = _ubicacion(f, manual) if f else ""
        partes.append(f"{ref} ({ubicacion})" if ubicacion else str(ref))
        if f and isinstance(f.get("nota"), str) and f["nota"].strip():
            notas.append(f"{ref}: {f['nota'].strip()}")
    return {"documento": manual.get("documento") or "Manual de Procedimientos de Consulta Externa (INCMNSZ)",
            "seccion": "; ".join(partes), "fragmentos": list(referencias),
            # Comentarios del catálogo sobre el alcance de cada apartado citado. Salen de manual.json,
            # no del modelo, y la persona los ve antes de aprobar.
            "notas": notas,
            # El README del agente 2 indica que manual.json contiene síntesis verificadas del manual
            # de 2023. Una referencia fuera de ese catálogo queda sin verificar.
            "verificada": todas_del_catalogo}


def _evidencia(ids):
    if not isinstance(ids, list):
        return ids  # el contrato reporta el error de formato
    salida = []
    for i in ids:
        if isinstance(i, dict):
            salida.append(i)
            continue
        tipo = next((t for p, t in TIPO_POR_PREFIJO.items() if isinstance(i, str) and i.startswith(p)), None)
        salida.append({"tipo": tipo or "desconocido", "id": i})
    return salida


def normalizar(datos):
    """Regresa el caso en el formato propio. Lanza NoEsPropuesta si no hay propuesta que revisar."""
    if not es_de_bernardo(datos):
        return datos

    if "propuesta" in datos:  # sobre completo
        if datos.get("version_contrato") not in (VERSION_CONTRATO, "2.0"):
            raise NoEsPropuesta(
                f"El sobre del agente 2 trae version_contrato {datos.get('version_contrato')!r}; este agente "
                f"lee la {VERSION_CONTRATO} y la 2.0. Hay que acordar el cambio antes de procesarlo.")
        estado = datos.get("estado")
        if estado != "ok":
            error = datos.get("error") or {}
            detalle = error.get("mensaje") or error.get("codigo") or "sin detalle"
            raise NoEsPropuesta(
                f"El agente 2 terminó con estado '{estado}' ({detalle}). Solo se revisan propuestas con "
                "estado 'ok'. Una incidencia técnica la debe revisar una persona, no este agente.")
        datos = datos["propuesta"]
        if not isinstance(datos, dict):
            raise NoEsPropuesta("El sobre del agente 2 no trae propuesta.")

    decision = DECISION.get(datos.get("decision"), datos.get("decision"))
    caso = {
        "id_caso": datos.get("id_caso"),
        "id_paciente": datos.get("id_paciente"),
        "id_seguimiento": datos.get("id_seguimiento"),
        "decision": decision,
        "accion": None,
        "registro_objetivo": None,
        "area_destino": datos.get("area_destino"),
        "evidencia": _evidencia(datos.get("evidencia")),
        "motivo": datos.get("motivo"),
        "referencia_manual": _referencia_manual(datos.get("referencias")),
        "origen": "agente 2 (contrato v1)",
    }
    if decision == "proponer_tarea":
        if datos.get("accion") is None or not isinstance(datos.get("registro_objetivo"), dict):
            raise NoEsPropuesta(
                "La tarea requiere accion y registro_objetivo explícitos. "
                "El contrato v1 de Bernardo solo trae texto libre; se necesita un mapeo revisado.")
        caso["accion"] = datos["accion"]
        caso["descripcion_accion"] = datos.get("accion_propuesta")
        caso["registro_objetivo"] = datos["registro_objetivo"]
    return caso
