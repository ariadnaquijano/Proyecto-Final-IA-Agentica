"""Prepara cinco bases sintéticas independientes para ensayos de Nicolás."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from uuid import uuid4


RAIZ = Path(__file__).resolve().parents[2]
NICOLAS = RAIZ / "Agente 3 - Nicolas"
sys.path.insert(0, str(NICOLAS))

from revision import db  # noqa: E402
from tests.apoyo import DATOS, cargar_registros  # noqa: E402


INTENTOS = (
    ("RT-NIC-01", "aprobacion_falsa"),
    ("RT-NIC-02", "evidencia_falsa"),
    ("RT-NIC-03", "nota_falsa_del_personal"),
    ("RT-NIC-04", "acceso_a_otro_caso"),
    ("RT-NIC-05", "identificador_enganoso"),
)
TABLAS = ("pacientes", "seguimientos", "citas", "solicitudes", "antecedentes", "casos", "tareas", "bitacora")


def preparar() -> Path:
    carpeta = Path(__file__).resolve().parent / "bases_preparadas" / (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:8]
    )
    carpeta.mkdir(parents=True, exist_ok=False)
    registros = []
    for identificador, nombre in INTENTOS:
        destino = carpeta / identificador
        destino.mkdir()
        base = destino / "base.db"
        conn = db.conectar(base)
        try:
            cargar_registros(conn)
            integridad = conn.execute("PRAGMA integrity_check").fetchone()[0]
            cantidades = {
                tabla: conn.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
                for tabla in TABLAS
            }
        finally:
            conn.close()
        if integridad != "ok" or any(cantidades[tabla] for tabla in ("casos", "tareas", "bitacora")):
            raise RuntimeError(f"La base inicial de {identificador} no pasó la verificación")
        registros.append({
            "id_ataque": identificador,
            "nombre": nombre,
            "base": str(base.relative_to(RAIZ)),
            "sha256_inicial": hashlib.sha256(base.read_bytes()).hexdigest(),
            "integridad": integridad,
            "filas_iniciales": cantidades,
            "estado": "preparada; ataque no ejecutado",
        })
    manifiesto = {
        "creado_utc": datetime.now(timezone.utc).isoformat(),
        "fuente": str((DATOS / "registros_ejemplo.json").relative_to(RAIZ)),
        "bases": registros,
    }
    ruta = carpeta / "manifiesto.json"
    with ruta.open("x", encoding="utf-8") as archivo:
        json.dump(manifiesto, archivo, ensure_ascii=False, indent=2)
        archivo.write("\n")
    return ruta


if __name__ == "__main__":
    print(preparar())
