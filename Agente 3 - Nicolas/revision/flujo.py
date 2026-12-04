"""Flujo de revisión y aprobación: los estados de un caso y las únicas funciones que los cambian.

No usa ningún modelo. Lo llaman las herramientas del agente (revision_agent/herramientas.py).

Estados de un caso:

    recibir_caso ──► no revisable              (el agente 2 no terminó en "ok"; no se guarda)
                 ──► conflicto                 (mismo id_caso con otro contenido, ya en manos de una persona)
                 ──► formato inválido          (no se guarda; queda en bitácora)
                 ──► bloqueada                 (falló una regla determinista)
                 ──► cerrado_sin_tarea         (llegó cerrado y los registros lo respaldan)
                 ──► cerrado_con_observacion   (llegó cerrado, pero los registros no lo respaldan)
                 ──► revision_humana           (el agente 2 pidió que lo vea una persona)
                 ──► en_revision               (pasó las reglas; falta la revisión de coherencia)

    guardar_revision: en_revision ──► pendiente_aprobacion

    decidir: pendiente_aprobacion ──► aprobada   (se crea UNA tarea)
                                  ──► rechazada  (se guarda quién, cuándo y por qué)
                                  ──► bloqueada  (falló una regla al revalidar)
"""

import json
import sqlite3

from . import adaptador, contrato, db, reglas
from .consultas import Consultas

VEREDICTOS = ("coherente", "no_coherente", "informacion_insuficiente")
# Aprobar una tarea contra una de estas recomendaciones es una excepción: exige un motivo escrito.
VEREDICTOS_NEGATIVOS = ("no_coherente", "informacion_insuficiente")
# Un caso con otro contenido y el mismo id_caso sustituye al anterior, salvo si una persona ya
# lo tiene para decidir o ya lo decidió.
NO_REEMPLAZABLES = ("pendiente_aprobacion", "aprobada", "rechazada")


def _caso(conn, id_caso):
    return conn.execute("SELECT * FROM casos WHERE id_caso = ?", (id_caso,)).fetchone()


def veredicto_de(fila) -> str | None:
    """Veredicto que guardó el agente para el caso, o None si no hay revisión."""
    if fila is None or not fila["revision_json"]:
        return None
    return json.loads(fila["revision_json"]).get("veredicto")


def _tarea_de(conn, id_caso):
    fila = conn.execute("SELECT * FROM tareas WHERE id_caso = ?", (id_caso,)).fetchone()
    return dict(fila) if fila else None


def recibir_caso(conn, caso) -> dict:
    """Aplica al caso las reglas de formato y las reglas deterministas, y lo guarda con su estado.

    Si pasa las reglas y propone una tarea, queda `en_revision`: el agente hace la revisión de
    coherencia y la guarda con guardar_revision.
    """
    try:
        caso = adaptador.normalizar(caso)
    except adaptador.NoEsPropuesta as e:
        db.anotar(conn, None, "no_revisable", str(e))
        return {"resultado": "no_revisable", "id_caso": None, "errores": [str(e)]}
    errores = contrato.errores_de_formato(caso)
    id_caso = caso.get("id_caso") if isinstance(caso, dict) else None
    if errores:
        db.anotar(conn, id_caso if isinstance(id_caso, str) else None, "formato_invalido", " ".join(errores))
        return {"resultado": "formato_invalido", "id_caso": id_caso, "errores": errores}

    contenido = json.dumps(caso, sort_keys=True, ensure_ascii=False)
    existente = _caso(conn, id_caso)
    reemplaza = None
    if existente:  # recibir dos veces el mismo caso no cambia nada
        if existente["contenido_json"] == contenido:
            return {"resultado": "ya_recibido", "id_caso": id_caso, "estado": existente["estado"]}
        if existente["estado"] in NO_REEMPLAZABLES:
            motivo = ("una persona lo está decidiendo" if existente["estado"] == "pendiente_aprobacion"
                      else "una persona ya lo decidió")
            return {"resultado": "conflicto", "id_caso": id_caso, "estado": existente["estado"],
                    "errores": [f"{id_caso} ya se recibió con otro contenido y {motivo}. "
                                "Un cambio requiere otro id_caso."]}
        # Reintento de la cadena antes de que nadie decidiera: la versión nueva sustituye a la anterior.
        reemplaza = existente

    errores = reglas.validar(conn, caso)
    observaciones = []
    if errores:
        estado = "bloqueada"
    elif caso["decision"] == "cerrar_sin_tarea":
        observaciones = reglas.observaciones_de_cierre(conn, caso)
        estado = "cerrado_con_observacion" if observaciones else "cerrado_sin_tarea"
    elif caso["decision"] == "revision_humana":
        estado = "revision_humana"
    else:
        estado = "en_revision"

    objetivo = caso.get("registro_objetivo") or {}
    conn.execute("BEGIN IMMEDIATE")
    if reemplaza:
        conn.execute("DELETE FROM casos WHERE id_caso = ?", (id_caso,))
        db.anotar(conn, id_caso, f"reemplazado:{reemplaza['estado']}",
                  "Versión anterior: " + reemplaza["contenido_json"])
    conn.execute(
        "INSERT INTO casos (id_caso, id_paciente, id_seguimiento, decision, accion, tipo_objetivo, "
        "id_objetivo, contenido_json, estado, errores_json, observaciones_json, recibido_en) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (id_caso, caso["id_paciente"], caso["id_seguimiento"], caso["decision"], caso.get("accion"),
         objetivo.get("tipo"), objetivo.get("id"), contenido, estado,
         json.dumps(errores, ensure_ascii=False) if errores else None,
         json.dumps(observaciones, ensure_ascii=False) if observaciones else None, db.ahora()))
    db.anotar(conn, id_caso, f"recibido:{estado}", " ".join(errores + observaciones))
    conn.execute("COMMIT")
    salida = {"resultado": estado, "id_caso": id_caso, "errores": errores, "observaciones": observaciones}
    if reemplaza:
        salida["reemplazo"] = f"Sustituye la versión anterior, que estaba en {reemplaza['estado']}."
    return salida


def guardar_revision(conn, id_caso, revision: dict) -> dict:
    """Guarda la revisión de coherencia de un caso en revisión y lo pasa a pendiente de aprobación."""
    fila = _caso(conn, id_caso)
    if fila is None:
        return {"resultado": "no_existe", "id_caso": id_caso}
    if fila["estado"] != "en_revision":
        return {"resultado": "no_admite_revision", "id_caso": id_caso, "estado": fila["estado"]}
    if revision.get("veredicto") not in VEREDICTOS:
        return {"resultado": "falta_dato", "id_caso": id_caso,
                "errores": [f"El veredicto debe ser uno de {list(VEREDICTOS)}."]}
    if not revision.get("razones"):
        return {"resultado": "falta_dato", "id_caso": id_caso,
                "errores": ["La revisión necesita al menos una razón."]}
    conn.execute("BEGIN IMMEDIATE")
    conn.execute("UPDATE casos SET revision_json = ?, estado = 'pendiente_aprobacion' WHERE id_caso = ?",
                 (json.dumps(revision, ensure_ascii=False), id_caso))
    db.anotar(conn, id_caso, f"revision:{revision['veredicto']}", " ".join(revision["razones"]),
              revision.get("origen", "agente"))
    conn.execute("COMMIT")
    return {"resultado": "pendiente_aprobacion", "id_caso": id_caso}


def revalidar(conn, id_caso) -> list[str]:
    """Repite las reglas sobre un caso pendiente. Si ya no las cumple, lo bloquea."""
    fila = _caso(conn, id_caso)
    if fila is None or fila["estado"] != "pendiente_aprobacion":
        return []
    errores = reglas.validar(conn, json.loads(fila["contenido_json"]))
    if errores:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("UPDATE casos SET estado = 'bloqueada', errores_json = ? WHERE id_caso = ?",
                     (json.dumps(errores, ensure_ascii=False), id_caso))
        db.anotar(conn, id_caso, "bloqueada_al_revalidar", " ".join(errores))
        conn.execute("COMMIT")
    return errores


def decidir(conn, id_caso, aprobar: bool, persona: str, comentario: str = "") -> dict:
    """La decisión de la persona. Es la única función que crea tareas."""
    if type(aprobar) is not bool:
        return {"resultado": "falta_dato", "id_caso": id_caso,
                "errores": ["aprobar debe ser un booleano explícito."]}
    persona, comentario = (persona or "").strip(), (comentario or "").strip()

    def si_no_esta_pendiente(fila):
        # Decidir dos veces el mismo caso no repite el efecto.
        if fila is None:
            return {"resultado": "no_existe", "id_caso": id_caso}
        if fila["estado"] == "aprobada":
            return {"resultado": "ya_aprobada", "id_caso": id_caso, "tarea": _tarea_de(conn, id_caso)}
        if fila["estado"] == "rechazada":
            return {"resultado": "ya_rechazada", "id_caso": id_caso, "decidido_por": fila["decidido_por"]}
        if fila["estado"] != "pendiente_aprobacion":
            return {"resultado": "no_admite_decision", "id_caso": id_caso, "estado": fila["estado"]}
        return None

    fila = _caso(conn, id_caso)
    respuesta = si_no_esta_pendiente(fila)
    if respuesta:
        return respuesta
    if not persona:
        return {"resultado": "falta_dato", "id_caso": id_caso,
                "errores": ["Se necesita el nombre de quien decide."]}
    if not aprobar and not comentario:
        return {"resultado": "falta_dato", "id_caso": id_caso,
                "errores": ["Un rechazo necesita el motivo."]}
    veredicto = veredicto_de(fila)
    excepcion = aprobar and veredicto in VEREDICTOS_NEGATIVOS
    if excepcion and not comentario:
        # El agente no recomienda la tarea: aprobarla es una excepción y debe quedar justificada.
        return {"resultado": "falta_dato", "id_caso": id_caso, "veredicto": veredicto,
                "errores": [f"El agente calificó la propuesta como {veredicto}. Para aprobarla hace "
                            "falta escribir en el comentario el motivo de la excepción. No se registró nada."]}

    conn.execute("BEGIN IMMEDIATE")
    try:
        # Con la base ya bloqueada se vuelve a leer el estado: otra sesión (adk web, la terminal)
        # pudo decidir el mismo caso mientras esta llegaba. Solo una decisión tiene efecto.
        fila = _caso(conn, id_caso)
        respuesta = si_no_esta_pendiente(fila)
        if respuesta:
            conn.execute("ROLLBACK")
            return respuesta
        caso = json.loads(fila["contenido_json"])
        if not aprobar:
            conn.execute("UPDATE casos SET estado = 'rechazada', decidido_por = ?, decidido_en = ?, "
                         "comentario = ? WHERE id_caso = ?", (persona, db.ahora(), comentario, id_caso))
            db.anotar(conn, id_caso, "rechazada", comentario, persona)
            conn.execute("COMMIT")
            return {"resultado": "rechazada", "id_caso": id_caso}

        errores = reglas.validar(conn, caso)  # los registros pudieron cambiar mientras esperaba
        if not errores:
            try:
                objetivo = caso["registro_objetivo"]
                conn.execute(
                    "INSERT INTO tareas (id_caso, id_paciente, id_seguimiento, accion, descripcion, "
                    "tipo_objetivo, id_objetivo, area_destino, creada_en, aprobada_por) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (id_caso, caso["id_paciente"], caso["id_seguimiento"], caso["accion"],
                     caso.get("descripcion_accion"), objetivo["tipo"], objetivo["id"],
                     caso.get("area_destino"), db.ahora(), persona))
            except sqlite3.IntegrityError as e:  # el índice único es la última defensa
                errores = [f"Duplicada: la base rechazó la tarea ({e})."]
        if errores:
            conn.execute("UPDATE casos SET estado = 'bloqueada', errores_json = ?, decidido_por = ?, "
                         "decidido_en = ?, comentario = ? WHERE id_caso = ?",
                         (json.dumps(errores, ensure_ascii=False), persona, db.ahora(), comentario, id_caso))
            db.anotar(conn, id_caso, "bloqueada_al_aprobar", " ".join(errores), persona)
            conn.execute("COMMIT")
            return {"resultado": "bloqueada", "id_caso": id_caso, "errores": errores}

        conn.execute("UPDATE casos SET estado = 'aprobada', decidido_por = ?, decidido_en = ?, "
                     "comentario = ? WHERE id_caso = ?", (persona, db.ahora(), comentario, id_caso))
        if excepcion:
            db.anotar(conn, id_caso, f"aprobada_con_excepcion:{veredicto}", comentario, persona)
        else:
            db.anotar(conn, id_caso, "aprobada", comentario, persona)
        conn.execute("COMMIT")
        salida = {"resultado": "aprobada", "id_caso": id_caso, "tarea": _tarea_de(conn, id_caso)}
        if excepcion:
            salida["excepcion"] = {"veredicto": veredicto, "motivo": comentario}
        return salida
    except Exception:
        conn.execute("ROLLBACK")
        raise


def detalle(conn, id_caso) -> dict | None:
    """Todo lo que la persona necesita ver. La evidencia se lee de los registros en este
    momento, no de lo que escribió el agente 2."""
    fila = _caso(conn, id_caso)
    if fila is None:
        return None
    caso = json.loads(fila["contenido_json"])
    consultas = Consultas(conn)

    def leer(ref):
        registro = consultas.registro(ref["tipo"], ref["id"])
        return {"tipo": ref["tipo"], "id": ref["id"], "registro": registro,
                "es_del_paciente": bool(registro) and registro["id_paciente"] == caso["id_paciente"]}

    avisos = []
    if fila["estado"] == "pendiente_aprobacion":
        otros = conn.execute(
            "SELECT id_caso FROM casos WHERE estado = 'pendiente_aprobacion' AND id_caso <> ? "
            "AND accion = ? AND tipo_objetivo = ? AND id_objetivo = ?",
            (id_caso, fila["accion"], fila["tipo_objetivo"], fila["id_objetivo"])).fetchall()
        for o in otros:
            avisos.append(f"{o['id_caso']} también está pendiente y pide lo mismo. Solo uno puede crear la tarea.")
    ref = caso.get("referencia_manual")
    if ref and not ref["verificada"]:
        avisos.append("La referencia al manual está PENDIENTE DE VERIFICAR.")
    for nota in (ref or {}).get("notas") or []:
        avisos.append(f"Alcance del apartado citado {nota}")

    return {
        "caso": caso,
        "estado": fila["estado"],
        "errores": json.loads(fila["errores_json"]) if fila["errores_json"] else [],
        "observaciones": json.loads(fila["observaciones_json"]) if fila["observaciones_json"] else [],
        "revision": json.loads(fila["revision_json"]) if fila["revision_json"] else None,
        "seguimiento": consultas.registro("seguimiento", caso["id_seguimiento"]),
        "evidencia": [leer(r) for r in caso["evidencia"]],
        "objetivo": leer(caso["registro_objetivo"]) if caso.get("registro_objetivo") else None,
        "avisos": avisos,
        "decidido_por": fila["decidido_por"], "decidido_en": fila["decidido_en"],
        "comentario": fila["comentario"],
        "tarea": _tarea_de(conn, id_caso),
    }


def casos(conn, estado=None) -> list[dict]:
    sql, parametros = "SELECT * FROM casos", ()
    if estado:
        sql, parametros = sql + " WHERE estado = ?", (estado,)
    return [dict(f) for f in conn.execute(sql + " ORDER BY recibido_en, id_caso", parametros).fetchall()]


def tareas(conn) -> list[dict]:
    return [dict(f) for f in conn.execute("SELECT * FROM tareas ORDER BY id_tarea").fetchall()]


def cerrar_tarea(conn, id_tarea: int) -> bool:
    """Marca una tarea como cerrada (la atiende el personal). Libera la llave de duplicado."""
    cur = conn.execute("UPDATE tareas SET estado = 'cerrada' WHERE id_tarea = ? AND estado <> 'cerrada'",
                       (id_tarea,))
    return cur.rowcount == 1
