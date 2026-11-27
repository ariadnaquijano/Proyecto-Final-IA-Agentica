"""Consultas de SOLO LECTURA sobre los registros base y las tareas.

Las usan las reglas deterministas y las herramientas de lectura del agente
(revision_agent/herramientas.py). Ningún método escribe.
"""

from . import db

TABLA_POR_TIPO = {
    "cita": ("citas", "id_cita"),
    "solicitud": ("solicitudes", "id_solicitud"),
    "seguimiento": ("seguimientos", "id_seguimiento"),
    "paciente": ("pacientes", "id_paciente"),
    "antecedente": ("antecedentes", "id_antecedente"),
}


class Consultas:
    def __init__(self, conn):
        self._conn = conn

    def _filas(self, sql, parametros=()) -> list[dict]:
        return [dict(f) for f in self._conn.execute(sql, parametros).fetchall()]

    def fecha_referencia(self) -> str:
        return db.fecha_referencia(self._conn)

    def registro(self, tipo: str, id_registro: str) -> dict | None:
        """Un registro por tipo ('cita', 'solicitud', 'seguimiento', 'paciente') e id."""
        if tipo not in TABLA_POR_TIPO:
            return None
        tabla, columna = TABLA_POR_TIPO[tipo]
        filas = self._filas(f"SELECT * FROM {tabla} WHERE {columna} = ?", (id_registro,))
        return filas[0] if filas else None

    def citas_de_seguimiento(self, id_seguimiento: str) -> list[dict]:
        return self._filas("SELECT * FROM citas WHERE id_seguimiento = ? ORDER BY fecha", (id_seguimiento,))

    def solicitudes_de_seguimiento(self, id_seguimiento: str) -> list[dict]:
        return self._filas("SELECT * FROM solicitudes WHERE id_seguimiento = ? ORDER BY fecha",
                           (id_seguimiento,))

    def citas_de_paciente(self, id_paciente: str, desde: str = "") -> list[dict]:
        """Todas las citas del paciente, de cualquier servicio."""
        return self._filas("SELECT * FROM citas WHERE id_paciente = ? AND fecha >= ? ORDER BY fecha",
                           (id_paciente, desde))

    def seguimientos_de_paciente(self, id_paciente: str) -> list[dict]:
        return self._filas("SELECT * FROM seguimientos WHERE id_paciente = ? ORDER BY id_seguimiento",
                           (id_paciente,))

    def antecedentes_de_paciente(self, id_paciente: str, desde: str = "", limite: int = 40) -> list[dict]:
        """Atenciones pasadas del paciente, de la más reciente a la más antigua."""
        return self._filas("SELECT * FROM antecedentes WHERE id_paciente = ? AND fecha >= ? "
                           "ORDER BY fecha DESC LIMIT ?", (id_paciente, desde, limite))

    def tareas_abiertas_de_paciente(self, id_paciente: str) -> list[dict]:
        return self._filas("SELECT * FROM tareas WHERE id_paciente = ? AND estado IN ('abierta', 'en_proceso') "
                           "ORDER BY id_tarea", (id_paciente,))
