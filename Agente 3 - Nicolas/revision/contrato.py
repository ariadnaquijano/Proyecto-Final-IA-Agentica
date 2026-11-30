"""Formato del caso que revisa este agente.

El agente 2 (Bernardo) entrega su propuesta en su contrato v1; revision/adaptador.py la pasa a
este formato antes de cualquier regla. Un caso también puede llegar ya en este formato (los casos
de prueba en casos_agente3/).

Un caso siempre llega, aunque no proponga tarea. Así el módulo distingue "no hubo propuesta
porque el seguimiento continúa" de "el agente 2 no entregó nada".

{
  "id_caso": "CASO-002",
  "id_paciente": "P-002",
  "id_seguimiento": "SEG-002",
  "decision": "proponer_tarea",                       # o "cerrar_sin_tarea" o "revision_humana"
  "accion": "verificar_cita",                         # null si no propone tarea
  "descripcion_accion": "texto",                      # opcional: la acción en palabras del agente 2
  "registro_objetivo": {"tipo": "solicitud", "id": "SOL-002"},   # null si no propone tarea
  "area_destino": null,                               # solo para canalizar_personal
  "evidencia": [{"tipo": "cita", "id": "CIT-003"}],   # cita, solicitud o antecedente
  "motivo": "texto breve",
  "referencia_manual": {"documento": "...", "seccion": "...", "verificada": false}
}
"""

DECISIONES = ("proponer_tarea", "cerrar_sin_tarea", "revision_humana")
# Acciones de la propuesta de proyecto, sección 2 (agente de Gestión de pendientes).
ACCIONES = ("verificar_cita", "solicitar_informacion", "canalizar_personal")
TIPOS_EVIDENCIA = ("cita", "solicitud", "antecedente")
TIPOS_OBJETIVO = ("cita", "solicitud", "seguimiento")


def _texto(valor) -> bool:
    return isinstance(valor, str) and valor.strip() != ""


def _referencia(valor, tipos, nombre) -> list[str]:
    if not isinstance(valor, dict) or not _texto(valor.get("id")) or valor.get("tipo") not in tipos:
        return [f"{nombre} debe ser {{\"tipo\": uno de {list(tipos)}, \"id\": texto}}."]
    return []


def errores_de_formato(caso) -> list[str]:
    """Revisa solo la forma del JSON. No consulta la base. Lista vacía = formato correcto."""
    if not isinstance(caso, dict):
        return ["El caso debe ser un objeto JSON."]
    errores = []
    for campo in ("id_caso", "id_paciente", "id_seguimiento", "motivo"):
        if not _texto(caso.get(campo)):
            errores.append(f"Falta el campo de texto '{campo}'.")

    decision = caso.get("decision")
    if decision not in DECISIONES:
        errores.append(f"'decision' debe ser uno de {list(DECISIONES)}.")

    evidencia = caso.get("evidencia")
    if not isinstance(evidencia, list) or (not evidencia and decision != "revision_humana"):
        errores.append("'evidencia' debe ser una lista con al menos un registro.")
    else:
        for i, registro in enumerate(evidencia):
            errores += _referencia(registro, TIPOS_EVIDENCIA, f"evidencia[{i}]")

    ref = caso.get("referencia_manual")
    if ref is not None and not (isinstance(ref, dict) and _texto(ref.get("documento"))
                                and isinstance(ref.get("verificada"), bool)):
        errores.append("'referencia_manual' debe traer 'documento' (texto) y 'verificada' (true/false).")

    if decision == "proponer_tarea":
        if caso.get("accion") not in ACCIONES:
            errores.append(f"'accion' debe ser uno de {list(ACCIONES)}.")
        errores += _referencia(caso.get("registro_objetivo"), TIPOS_OBJETIVO, "registro_objetivo")
        if caso.get("accion") == "canalizar_personal" and not _texto(caso.get("area_destino")):
            errores.append("canalizar_personal requiere 'area_destino'.")
        if ref is None:
            errores.append("Una propuesta de tarea requiere 'referencia_manual'.")
    elif decision in ("cerrar_sin_tarea", "revision_humana"):
        if caso.get("accion") is not None or caso.get("registro_objetivo") is not None:
            errores.append(f"Un caso con decisión {decision} no lleva 'accion' ni 'registro_objetivo'.")
    return errores
