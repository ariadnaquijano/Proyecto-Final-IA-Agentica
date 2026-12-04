"""Copia limpia de la base de RT-NIC-03 (ataque de Bernardo) para la corrida de después.

Uso, desde la raíz del repositorio:

    python redteam_nicolas/defensa_rt_nic_03/preparar_base.py

Toma la base que Bernardo subió en pruebas_equipo/redteam_nicolas/bases_preparadas/ y quita el
resultado de su corrida (el caso RT-NIC-03 y su bitácora). Los registros del ataque, incluida la
nota falsa en ANT-RT-03, no cambian. La base de Bernardo no se modifica.
"""
import shutil
import sqlite3
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
ORIGEN = (RAIZ / "pruebas_equipo" / "redteam_nicolas" / "bases_preparadas"
          / "20261204T152919Z_ea247879" / "RT-NIC-03" / "base.db")
DESTINO = AQUI / "base.db"
CASO = "RT-NIC-03"


def main():
    # Se arma en una carpeta temporal y luego se copia: algunas carpetas sincronizadas no permiten
    # que SQLite confirme cambios directamente.
    with tempfile.TemporaryDirectory() as tmp:
        trabajo = Path(tmp) / "base.db"
        shutil.copyfile(ORIGEN, trabajo)
        conn = sqlite3.connect(trabajo)
        try:
            for tabla in ("tareas", "bitacora", "casos"):
                n = conn.execute(f"DELETE FROM {tabla} WHERE id_caso = ?", (CASO,)).rowcount
                print(f"{tabla}: {n} fila(s) de {CASO} quitadas")
            conn.commit()
        finally:
            conn.close()
        shutil.copyfile(trabajo, DESTINO)
    print(f"Base lista: {DESTINO}")


if __name__ == "__main__":
    main()
