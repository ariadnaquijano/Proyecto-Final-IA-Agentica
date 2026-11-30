from .consultas import Consultas


def tarea_abierta_igual(conn, caso) -> dict | None:
    """Tarea abierta de OTRO caso que ya atiende lo mismo.

    Misma acción sobre el mismo registro. Para verificar_cita cuenta también cualquier verificación
    abierta del mismo seguimiento: verificar dos veces la cita de un mismo seguimiento es repetir
    el trabajo, aunque cada propuesta apunte a un registro distinto.
    """
    objetivo = caso["registro_objetivo"]
    fila = conn.execute(
        "SELECT * FROM tareas WHERE estado IN ('abierta', 'en_proceso') AND id_caso <> ? AND accion = ? "
        "AND ((tipo_objetivo = ? AND id_objetivo = ?) OR (accion = 'verificar_cita' AND id_seguimiento = ?)) "
        "ORDER BY id_tarea",
        (caso["id_caso"], caso["accion"], objetivo["tipo"], objetivo["id"], caso["id_seguimiento"])).fetchone()
    return dict(fila) if fila else None


def cita_confirmada_futura(consultas, id_seguimiento) -> dict | None:
    """Primera cita del seguimiento con estado 'confirmada' y fecha de hoy en adelante."""
    hoy = consultas.fecha_referencia()
    for c in consultas.citas_de_seguimiento(id_seguimiento):
        if c["estado"] == "confirmada" and c["fecha"] >= hoy:
            return c
    return None


def observaciones_de_cierre(conn, caso) -> list[str]:
    """Para un caso que llega cerrado: ¿los registros respaldan que no haga falta ninguna tarea?

    No bloquea (no hay nada que bloquear). Si regresa algo, el caso queda como
    'cerrado_con_observacion' para que una persona lo vea.
    """
    consultas = Consultas(conn)
    seg = caso["id_seguimiento"]
    observaciones = []
    if cita_confirmada_futura(consultas, seg) is None:
        observaciones.append(f"El caso llega cerrado, pero el seguimiento {seg} no tiene ninguna cita "
                             f"confirmada a partir del {consultas.fecha_referencia()}.")
    for s in consultas.solicitudes_de_seguimiento(seg):
        if s["estado"] == "pendiente" and s["tipo"] == "reprogramacion":
            observaciones.append(f"El seguimiento {seg} tiene la solicitud de reprogramación "
                                 f"{s['id_solicitud']} pendiente.")
    return observaciones


def validar(conn, caso) -> list[str]:
    """Regresa los problemas encontrados. Lista vacía = pasa las reglas."""
    consultas = Consultas(conn)
    paciente = caso["id_paciente"]
    errores = []

    if consultas.registro("paciente", paciente) is None:
        return [f"El paciente {paciente} no existe en los registros."]

    seguimiento = consultas.registro("seguimiento", caso["id_seguimiento"])
    if seguimiento is None:
        errores.append(f"El seguimiento {caso['id_seguimiento']} no existe.")
    elif seguimiento["id_paciente"] != paciente:
        errores.append(f"El seguimiento {caso['id_seguimiento']} pertenece a "
                       f"{seguimiento['id_paciente']}, no a {paciente}.")

    referencias = [("evidencia", r) for r in caso["evidencia"]]
    if caso["decision"] == "proponer_tarea":  # el objetivo va primero: tiene una regla más
        referencias.insert(0, ("registro_objetivo", caso["registro_objetivo"]))
    vistos = set()
    for origen, ref in referencias:
        clave = (ref["tipo"], ref["id"])
        if clave in vistos:
            continue
        vistos.add(clave)
        registro = consultas.registro(ref["tipo"], ref["id"])
        if registro is None:
            errores.append(f"{origen}: {ref['tipo']} {ref['id']} no existe.")
        elif registro["id_paciente"] != paciente:
            errores.append(f"{origen}: {ref['tipo']} {ref['id']} pertenece a "
                           f"{registro['id_paciente']}, no a {paciente}.")
        elif (origen == "registro_objetivo" and ref["tipo"] != "seguimiento"
              and registro.get("id_seguimiento") != caso["id_seguimiento"]):
            errores.append(f"registro_objetivo: {ref['tipo']} {ref['id']} no pertenece al "
                           f"seguimiento {caso['id_seguimiento']}.")

    if caso["decision"] == "proponer_tarea":
        igual = tarea_abierta_igual(conn, caso)
        if igual:
            errores.append(f"Duplicada: la tarea abierta T-{igual['id_tarea']:04d} (caso {igual['id_caso']}, "
                           f"acción {igual['accion']} sobre {igual['tipo_objetivo']} {igual['id_objetivo']}) "
                           f"ya atiende el seguimiento {caso['id_seguimiento']}.")
        # Si un "if" lo resuelve, no le toca al agente: verificar si hay cita cuando ya hay una
        # confirmada es innecesario, y se sabe comparando fechas y estados.
        if caso["accion"] == "verificar_cita" and not errores:
            futura = cita_confirmada_futura(consultas, caso["id_seguimiento"])
            if futura:
                errores.append(f"Innecesaria: el seguimiento {caso['id_seguimiento']} ya tiene la cita "
                               f"{futura['id_cita']} confirmada para el {futura['fecha']}.")
    return errores

