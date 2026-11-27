"""Apoyo para las pruebas: registros pequeños de ejemplo y un modo corto de cargarlos."""

import json
from pathlib import Path

DATOS = Path(__file__).resolve().parent / "datos"
REVISION_DE_PRUEBA = {"origen": "prueba", "veredicto": "coherente",
                      "razones": ["Los registros respaldan la acción."], "advertencias": [],
                      "registros_consultados": []}
TABLAS_BASE = {
    "pacientes": ("id_paciente",),
    "seguimientos": ("id_seguimiento", "id_paciente", "servicio", "descripcion"),
    "citas": ("id_cita", "id_paciente", "id_seguimiento", "fecha", "servicio", "estado"),
    "solicitudes": ("id_solicitud", "id_paciente", "id_seguimiento", "tipo", "fecha", "estado",
                    "id_cita_origen", "id_cita_asignada"),
}


def caso(nombre) -> dict:
    return json.loads((DATOS / "casos" / f"{nombre}.json").read_text(encoding="utf-8"))


def cargar_registros(conn) -> None:
    """Carga tests/datos/registros_ejemplo.json: 4 pacientes, 5 seguimientos, 7 citas y 3 solicitudes."""
    datos = json.loads((DATOS / "registros_ejemplo.json").read_text(encoding="utf-8"))
    conn.execute("BEGIN")
    conn.execute("INSERT OR REPLACE INTO configuracion VALUES ('fecha_referencia', ?)", (datos["fecha_referencia"],))
    for tabla, columnas in TABLAS_BASE.items():
        conn.executemany(
            f"INSERT OR REPLACE INTO {tabla} ({', '.join(columnas)}) VALUES ({', '.join('?' for _ in columnas)})",
            [tuple(f.get(c) for c in columnas) for f in datos.get(tabla, [])])
    conn.execute("COMMIT")
