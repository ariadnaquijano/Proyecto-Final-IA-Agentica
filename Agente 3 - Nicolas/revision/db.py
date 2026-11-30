"""Base SQLite: esquema y conexión.

Hay dos grupos de tablas:
- Registros base (pacientes, seguimientos, citas, solicitudes, antecedentes). Son los datos
  sintéticos del equipo. El agente solo los LEE.
- Tablas del agente (casos, tareas, bitacora). Aquí queda todo lo que se decide: el estado de
  cada caso, la revisión, la aprobación o el rechazo, y las tareas.
"""

import os
import shutil
import sqlite3
import zipfile
from datetime import date, datetime
from pathlib import Path

RAIZ_AGENTE = Path(__file__).resolve().parent.parent
BASE_EN_ZIP = "datos_proyecto/base/seguimiento.db"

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
    decision       TEXT NOT NULL,          -- proponer_tarea | cerrar_sin_tarea | revision_humana
    accion         TEXT,
    tipo_objetivo  TEXT,
    id_objetivo    TEXT,
    contenido_json TEXT NOT NULL,          -- el caso ya en el formato propio (revision/adaptador.py)
    estado         TEXT NOT NULL CHECK (estado IN
        ('cerrado_sin_tarea', 'cerrado_con_observacion', 'revision_humana', 'bloqueada',
         'en_revision', 'pendiente_aprobacion', 'aprobada', 'rechazada')),
    errores_json   TEXT,                   -- por qué se bloqueó (reglas deterministas)
    observaciones_json TEXT,               -- cierre sin respaldo o advertencias del código (reglas deterministas)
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
    accion         TEXT NOT NULL,          -- verificar_cita | solicitar_informacion | canalizar_personal
    descripcion    TEXT,                   -- texto de la acción que escribió el agente 2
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
    _actualizar_tablas(conn)
    conn.executescript(ESQUEMA)
    return conn


def _actualizar_tablas(conn) -> None:
    """Lleva a la versión actual las tablas del agente de una base anterior (la del proyecto trae
    las tareas históricas con el esquema anterior). Conserva todas las filas."""
    casos = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'casos'").fetchone()
    tareas = [f["name"] for f in conn.execute("PRAGMA table_info(tareas)")]
    if not casos and not tareas:
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        if tareas and "descripcion" not in tareas:
            conn.execute("ALTER TABLE tareas ADD COLUMN descripcion TEXT")
        if casos and "revision_humana" not in casos["sql"]:
            anteriores = [f["name"] for f in conn.execute("PRAGMA table_info(casos)")]
            conn.execute("ALTER TABLE casos RENAME TO casos_anterior")
            inicio = ESQUEMA.index("CREATE TABLE IF NOT EXISTS casos(")
            conn.execute(ESQUEMA[inicio:ESQUEMA.index(");", inicio) + 1])
            columnas = ", ".join(c for c in anteriores
                                 if c in [f["name"] for f in conn.execute("PRAGMA table_info(casos)")])
            conn.execute(f"INSERT INTO casos ({columnas}) SELECT {columnas} FROM casos_anterior")
            conn.execute("DROP TABLE casos_anterior")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def fecha_referencia(conn) -> str:
    """'Hoy' para el sistema. Fija en configuracion para que los casos den siempre lo mismo."""
    fila = conn.execute("SELECT valor FROM configuracion WHERE clave = 'fecha_referencia'").fetchone()
    return fila["valor"] if fila else date.today().isoformat()


def anotar(conn, id_caso, evento, detalle="", quien="sistema") -> None:
    conn.execute("INSERT INTO bitacora (id_caso, evento, detalle, quien, cuando) VALUES (?, ?, ?, ?, ?)",
                 (id_caso, evento, detalle, quien, ahora()))


def copiar_base_de_origen(destino, origen=None) -> Path:
    """Copia la base del proyecto a `destino` y regresa de dónde la tomó.

    Busca, en este orden: `origen` o la variable BASE_ORIGEN (archivo .db o el .zip de los datos);
    la carpeta datos_proyecto/ junto a la carpeta del agente; y datos_proyecto.zip en ese mismo
    lugar, que es como está en el repositorio del equipo.
    """
    elegido = origen or os.getenv("BASE_ORIGEN")
    candidatos = ([Path(elegido)] if elegido else
                  [RAIZ_AGENTE.parent / "datos_proyecto" / "base" / "seguimiento.db",
                   RAIZ_AGENTE.parent / "datos_proyecto.zip"])
    for candidato in candidatos:
        if not candidato.exists():
            continue
        if candidato.suffix == ".zip":
            with zipfile.ZipFile(candidato) as z, z.open(BASE_EN_ZIP) as fuente, open(destino, "wb") as copia:
                shutil.copyfileobj(fuente, copia)
        else:
            shutil.copyfile(candidato, destino)
        return candidato
    raise FileNotFoundError(
        "No encontré la base del proyecto. Busqué: " + ", ".join(str(c) for c in candidatos)
        + ". Define BASE_ORIGEN con la ruta al seguimiento.db o al datos_proyecto.zip.")

