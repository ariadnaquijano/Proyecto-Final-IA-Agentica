"""Base SQLite: esquema y conexión.

Hay dos grupos de tablas:
- Registros base (pacientes, seguimientos, citas, solicitudes, antecedentes). Son los datos
  sintéticos del equipo. El agente solo los LEE.
- Tablas del agente (casos, tareas, bitacora). Aquí queda todo lo que se decide: el estado de
  cada caso, la revisión, la aprobación o el rechazo, y las tareas.
"""

import sqlite3
from datetime import date, datetime

ESQUEMA = """
CREATE TABLE IF NOT EXISTS configuracion(
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

-- ---------- registros base (solo lectura para este módulo) ----------
CREATE TABLE IF NOT EXISTS pacientes(
    id_paciente TEXT PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS seguimientos(
    id_seguimiento TEXT PRIMARY KEY,
    id_paciente    TEXT NOT NULL,
    servicio       TEXT NOT NULL,
    descripcion    TEXT
);
CREATE TABLE IF NOT EXISTS citas(
    id_cita        TEXT PRIMARY KEY,
    id_paciente    TEXT NOT NULL,
    id_seguimiento TEXT,
    fecha          TEXT NOT NULL,          -- AAAA-MM-DD
    servicio       TEXT NOT NULL,
    estado         TEXT NOT NULL           -- confirmada | asistida | no_asistida | cancelada
);
CREATE TABLE IF NOT EXISTS solicitudes(
    id_solicitud     TEXT PRIMARY KEY,
    id_paciente      TEXT NOT NULL,
    id_seguimiento   TEXT,
    tipo             TEXT NOT NULL,        -- p. ej. reprogramacion
    fecha            TEXT NOT NULL,
    estado           TEXT NOT NULL,        -- pendiente | atendida | cancelada
    id_cita_origen   TEXT,                 -- cita que se pidió reprogramar
    id_cita_asignada TEXT                  -- cita nueva; vacío = sigue sin fecha
);

CREATE TABLE IF NOT EXISTS antecedentes(
    id_antecedente TEXT PRIMARY KEY,
    id_paciente    TEXT NOT NULL,
    fecha          TEXT NOT NULL,
    servicio       TEXT NOT NULL,
    tipo_atencion  TEXT NOT NULL,          -- consulta | urgencias | hospitalizacion | domicilio
    descripcion    TEXT,
    motivo         TEXT,
    origen         TEXT NOT NULL           -- synthea | generado
);

-- ---------- tablas del módulo ----------
CREATE TABLE IF NOT EXISTS casos(
    id_caso        TEXT PRIMARY KEY,       -- un caso se recibe una sola vez
    id_paciente    TEXT NOT NULL,
    id_seguimiento TEXT NOT NULL,
    decision       TEXT NOT NULL,          -- proponer_tarea | cerrar_sin_tarea
    accion         TEXT,
    tipo_objetivo  TEXT,
    id_objetivo    TEXT,
    contenido_json TEXT NOT NULL,          -- el caso tal como llegó de Bernardo
    estado         TEXT NOT NULL CHECK (estado IN
        ('cerrado_sin_tarea', 'cerrado_con_observacion', 'bloqueada', 'en_revision',
         'pendiente_aprobacion', 'aprobada', 'rechazada')),
    errores_json   TEXT,                   -- por qué se bloqueó (reglas deterministas)
    observaciones_json TEXT,               -- cierre sin respaldo en los registros (reglas deterministas)
    revision_json  TEXT,                   -- respuesta de la revisión de coherencia
    recibido_en    TEXT NOT NULL,
    decidido_por   TEXT,
    decidido_en    TEXT,
    comentario     TEXT
);
CREATE TABLE IF NOT EXISTS tareas(
    id_tarea       INTEGER PRIMARY KEY AUTOINCREMENT,
    id_caso        TEXT NOT NULL UNIQUE REFERENCES casos(id_caso),  -- un caso crea a lo más una tarea
    id_paciente    TEXT NOT NULL,
    id_seguimiento TEXT NOT NULL,
    accion         TEXT NOT NULL,
    tipo_objetivo  TEXT NOT NULL,
    id_objetivo    TEXT NOT NULL,
    area_destino   TEXT,
    estado         TEXT NOT NULL DEFAULT 'abierta'
                   CHECK (estado IN ('abierta', 'en_proceso', 'cerrada')),
    creada_en      TEXT NOT NULL,
    aprobada_por   TEXT NOT NULL
);
-- Definición de duplicado: misma acción sobre el mismo registro, entre tareas abiertas.
-- Lo garantiza la base, no el código: un segundo INSERT igual falla.
CREATE UNIQUE INDEX IF NOT EXISTS una_tarea_abierta_por_accion_y_registro
    ON tareas(accion, tipo_objetivo, id_objetivo)
    WHERE estado IN ('abierta', 'en_proceso');

CREATE TABLE IF NOT EXISTS bitacora(
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    id_caso TEXT,
    evento  TEXT NOT NULL,
    detalle TEXT,
    quien   TEXT,
    cuando  TEXT NOT NULL
);
"""

def conectar(ruta) -> sqlite3.Connection:
    """Abre (o crea) la base en `ruta`. Las transacciones se manejan a mano con BEGIN/COMMIT."""
    conn = sqlite3.connect(str(ruta), isolation_level=None)
    conn.row_factory = sqlite3.Row
    columnas = [f["name"] for f in conn.execute("PRAGMA table_info(casos)")]
    if columnas and "observaciones_json" not in columnas:
        conn.close()
        raise RuntimeError(f"{ruta} tiene una versión anterior de las tablas. Borra ese archivo.")
    conn.executescript(ESQUEMA)
    return conn


def ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def fecha_referencia(conn) -> str:
    """'Hoy' para el sistema. Fija en configuracion para que los casos den siempre lo mismo."""
    fila = conn.execute("SELECT valor FROM configuracion WHERE clave = 'fecha_referencia'").fetchone()
    return fila["valor"] if fila else date.today().isoformat()


def anotar(conn, id_caso, evento, detalle="", quien="sistema") -> None:
    conn.execute("INSERT INTO bitacora (id_caso, evento, detalle, quien, cuando) VALUES (?, ?, ?, ?, ?)",
                 (id_caso, evento, detalle, quien, ahora()))
