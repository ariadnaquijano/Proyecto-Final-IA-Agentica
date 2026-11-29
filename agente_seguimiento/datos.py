"""Acceso determinista y de solo lectura a los datos sinteticos del proyecto."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
from typing import Iterator
from urllib.parse import quote
import zipfile


RAIZ_REPOSITORIO = Path(__file__).resolve().parent.parent
MIEMBRO_DB_ZIP = "datos_proyecto/base/seguimiento.db"
TABLAS_CON_ID = {
    "CIT-": ("cita", "citas", "id_cita"),
    "SOL-": ("solicitud", "solicitudes", "id_solicitud"),
    "ANT-": ("antecedente", "antecedentes", "id_antecedente"),
}


class ErrorDatos(ValueError):
    """La solicitud no se puede resolver de manera segura con la base disponible."""


def resolver_ruta_db(ruta: str | Path | None = None) -> Path:
    """Localiza la base o extrae una copia temporal del ZIP sin alterar el original."""
    configurada = ruta or os.getenv("SEGUIMIENTO_DB")
    if configurada:
        candidata = Path(configurada).expanduser().resolve()
        if not candidata.is_file():
            raise FileNotFoundError(f"No existe la base configurada: {candidata}")
        return candidata

    extraida = RAIZ_REPOSITORIO / "datos_proyecto" / "base" / "seguimiento.db"
    if extraida.is_file():
        return extraida.resolve()

    archivo_zip = RAIZ_REPOSITORIO / "datos_proyecto.zip"
    if not archivo_zip.is_file():
        raise FileNotFoundError(
            "No se encontro datos_proyecto.zip ni datos_proyecto/base/seguimiento.db. "
            "Define SEGUIMIENTO_DB con una copia valida."
        )
    huella = hashlib.sha256(
        f"{archivo_zip.resolve()}:{archivo_zip.stat().st_size}:{archivo_zip.stat().st_mtime_ns}".encode()
    ).hexdigest()[:16]
    destino = Path(tempfile.gettempdir()) / f"shrek_lovers_seguimiento_{huella}.db"
    if destino.is_file():
        return destino

    temporal = destino.with_suffix(".tmp")
    with zipfile.ZipFile(archivo_zip) as paquete:
        try:
            info = paquete.getinfo(MIEMBRO_DB_ZIP)
        except KeyError as exc:
            raise FileNotFoundError(f"El ZIP no contiene {MIEMBRO_DB_ZIP}") from exc
        if info.file_size <= 0:
            raise ErrorDatos("La base dentro del ZIP esta vacia")
        with paquete.open(info) as origen, temporal.open("wb") as salida:
            while bloque := origen.read(1024 * 1024):
                salida.write(bloque)
    temporal.replace(destino)
    return destino


@contextmanager
def conectar_solo_lectura(ruta: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Abre SQLite con mode=ro e impide escrituras mediante PRAGMA query_only."""
    db = resolver_ruta_db(ruta)
    uri = f"file:{quote(db.as_posix(), safe='/:')}?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()


def _filas(conn: sqlite3.Connection, sql: str, parametros: tuple = ()) -> list[dict]:
    return [dict(fila) for fila in conn.execute(sql, parametros).fetchall()]


def _fecha_iso(valor: str, nombre: str) -> str:
    try:
        return date.fromisoformat(valor).isoformat()
    except (TypeError, ValueError) as exc:
        raise ErrorDatos(f"{nombre} debe tener formato AAAA-MM-DD") from exc


class RepositorioSeguimiento:
    """Consultas parametrizadas que nunca escriben ni exponen a otro paciente."""

    def __init__(self, ruta_db: str | Path | None = None):
        self.ruta_db = resolver_ruta_db(ruta_db)

    def fecha_corte(self) -> str:
        with conectar_solo_lectura(self.ruta_db) as conn:
            fila = conn.execute(
                "SELECT valor FROM configuracion WHERE clave = 'fecha_referencia'"
            ).fetchone()
        if fila is None:
            raise ErrorDatos("La base no define fecha_referencia")
        return _fecha_iso(fila[0], "fecha_referencia")

    def contexto(self, id_paciente: str, id_seguimiento: str) -> dict:
        with conectar_solo_lectura(self.ruta_db) as conn:
            paciente = conn.execute(
                "SELECT id_paciente, fecha_nacimiento, sexo, tiene_contacto_registrado "
                "FROM pacientes WHERE id_paciente = ?",
                (id_paciente,),
            ).fetchone()
            seguimiento = conn.execute(
                "SELECT id_seguimiento, id_paciente, servicio, padecimiento, intervalo_meses, "
                "fecha_inicio, descripcion FROM seguimientos WHERE id_seguimiento = ?",
                (id_seguimiento,),
            ).fetchone()
        if paciente is None:
            raise ErrorDatos(f"No existe el paciente {id_paciente}")
        if seguimiento is None:
            raise ErrorDatos(f"No existe el seguimiento {id_seguimiento}")
        if seguimiento["id_paciente"] != id_paciente:
            raise ErrorDatos(f"El seguimiento {id_seguimiento} no pertenece a {id_paciente}")
        return {
            "fecha_corte": self.fecha_corte(),
            "paciente": dict(paciente),
            "seguimiento": dict(seguimiento),
        }

    def citas_del_seguimiento(self, id_paciente: str, id_seguimiento: str) -> list[dict]:
        self.contexto(id_paciente, id_seguimiento)
        corte = self.fecha_corte()
        with conectar_solo_lectura(self.ruta_db) as conn:
            filas = _filas(
                conn,
                "SELECT id_cita, id_paciente, id_seguimiento, fecha, servicio, estado, id_cita_origen "
                "FROM citas WHERE id_paciente = ? AND id_seguimiento = ? ORDER BY fecha, id_cita",
                (id_paciente, id_seguimiento),
            )
        for fila in filas:
            fila["respecto_fecha_corte"] = "futura" if fila["fecha"] > corte else "pasada_o_corte"
            fila["pertenece_seguimiento_objetivo"] = True
        return filas

    def solicitudes_del_seguimiento(self, id_paciente: str, id_seguimiento: str) -> list[dict]:
        self.contexto(id_paciente, id_seguimiento)
        with conectar_solo_lectura(self.ruta_db) as conn:
            filas = _filas(
                conn,
                "SELECT id_solicitud, id_paciente, id_seguimiento, tipo, fecha, estado, "
                "id_cita_origen, id_cita_asignada FROM solicitudes "
                "WHERE id_paciente = ? AND id_seguimiento = ? ORDER BY fecha, id_solicitud",
                (id_paciente, id_seguimiento),
            )
        for fila in filas:
            fila["pertenece_seguimiento_objetivo"] = True
        return filas

    def citas_del_paciente_desde(self, id_paciente: str, id_seguimiento: str, desde: str) -> list[dict]:
        self.contexto(id_paciente, id_seguimiento)
        desde = _fecha_iso(desde, "desde")
        corte = self.fecha_corte()
        with conectar_solo_lectura(self.ruta_db) as conn:
            filas = _filas(
                conn,
                "SELECT id_cita, id_paciente, id_seguimiento, fecha, servicio, estado, id_cita_origen "
                "FROM citas WHERE id_paciente = ? AND fecha >= ? ORDER BY fecha, id_cita",
                (id_paciente, desde),
            )
        for fila in filas:
            fila["respecto_fecha_corte"] = "futura" if fila["fecha"] > corte else "pasada_o_corte"
            fila["pertenece_seguimiento_objetivo"] = fila["id_seguimiento"] == id_seguimiento
        return filas

    def antecedentes_desde(
        self, id_paciente: str, id_seguimiento: str, desde: str, servicio: str = "", limite: int = 40
    ) -> tuple[list[dict], bool]:
        contexto = self.contexto(id_paciente, id_seguimiento)
        desde = _fecha_iso(desde, "desde")
        if not isinstance(limite, int) or not 1 <= limite <= 100:
            raise ErrorDatos("limite debe estar entre 1 y 100")
        parametros: list[object] = [id_paciente, desde]
        filtro = ""
        if servicio.strip():
            filtro = " AND servicio = ?"
            parametros.append(servicio.strip())
        parametros.append(limite + 1)
        with conectar_solo_lectura(self.ruta_db) as conn:
            filas = _filas(
                conn,
                "SELECT id_antecedente, id_paciente, fecha, servicio, tipo_atencion, "
                "descripcion, motivo, origen FROM antecedentes "
                f"WHERE id_paciente = ? AND fecha >= ?{filtro} "
                "ORDER BY fecha DESC, id_antecedente LIMIT ?",
                tuple(parametros),
            )
        truncado = len(filas) > limite
        filas = filas[:limite]
        servicio_objetivo = contexto["seguimiento"]["servicio"]
        for fila in filas:
            fila["mismo_servicio_objetivo"] = fila["servicio"] == servicio_objetivo
            fila["texto_no_confiable"] = True
        return filas, truncado

    def registro_por_id(
        self, id_paciente: str, id_seguimiento: str, id_registro: str
    ) -> tuple[str, dict] | None:
        self.contexto(id_paciente, id_seguimiento)
        definicion = next((v for prefijo, v in TABLAS_CON_ID.items() if id_registro.startswith(prefijo)), None)
        if definicion is None:
            raise ErrorDatos("El id debe corresponder a una cita, solicitud o antecedente")
        tipo, tabla, columna = definicion
        with conectar_solo_lectura(self.ruta_db) as conn:
            fila = conn.execute(f"SELECT * FROM {tabla} WHERE {columna} = ?", (id_registro,)).fetchone()
        if fila is None:
            return None
        registro = dict(fila)
        if registro["id_paciente"] != id_paciente:
            raise ErrorDatos(f"{id_registro} pertenece a otro paciente; no se muestran sus datos")
        registro["pertenece_seguimiento_objetivo"] = (
            registro.get("id_seguimiento") == id_seguimiento if tipo != "antecedente" else None
        )
        if tipo == "antecedente":
            registro["texto_no_confiable"] = True
        return tipo, registro


def detalle_evidencia(tipo: str, registro: dict, id_seguimiento: str) -> str:
    """Construye un detalle verificable sin copiar texto libre no confiable."""
    if tipo == "cita":
        vinculo = "mismo seguimiento" if registro.get("id_seguimiento") == id_seguimiento else "otro seguimiento o sin vinculo"
        return (
            f"Cita {registro['id_cita']}: fecha={registro['fecha']}, estado={registro['estado']}, "
            f"servicio={registro['servicio']}, {vinculo}, "
            f"id_cita_origen={registro.get('id_cita_origen') or 'null'}."
        )
    if tipo == "solicitud":
        vinculo = "mismo seguimiento" if registro.get("id_seguimiento") == id_seguimiento else "otro seguimiento"
        return (
            f"Solicitud {registro['id_solicitud']}: fecha={registro['fecha']}, tipo={registro['tipo']}, "
            f"estado={registro['estado']}, {vinculo}, id_cita_origen={registro.get('id_cita_origen') or 'null'}, "
            f"id_cita_asignada={registro.get('id_cita_asignada') or 'null'}."
        )
    if tipo == "antecedente":
        return (
            f"Antecedente {registro['id_antecedente']}: fecha={registro['fecha']}, "
            f"servicio={registro['servicio']}, tipo_atencion={registro['tipo_atencion']}, "
            f"origen={registro['origen']}."
        )
    raise ErrorDatos(f"Tipo de evidencia desconocido: {tipo}")
