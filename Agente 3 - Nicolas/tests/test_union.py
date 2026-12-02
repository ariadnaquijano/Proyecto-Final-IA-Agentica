"""Pruebas de la unión con el agente 2 (Bernardo): su formato, sus estados y la función de entrada.

No usan Gemini. Las propuestas siguen el contrato v1 de Bernardo (bernardo/contratos/v1/).

    python -m unittest tests.test_union -v
"""

import asyncio
import json
import logging
import os
import sqlite3
import tempfile
import unittest
import warnings
from pathlib import Path

from revision import adaptador, db, flujo
from revision_agent import herramientas
from tests.apoyo import REVISION_DE_PRUEBA, cargar_registros, caso
from tests.test_agente_adk import ModeloGuion

PERSONA = "Ana Revisora"


def propuesta(**cambios) -> dict:
    """Propuesta de Bernardo para P-002: SOL-002 sigue pendiente tras la cancelación de CIT-003."""
    base = {"id_caso": "CASO-B01", "id_paciente": "P-002", "id_seguimiento": "SEG-002",
            "decision": "proponer_tarea",
            "accion": "verificar_cita", "registro_objetivo": {"tipo": "seguimiento", "id": "SEG-002"},
            "accion_propuesta": "Verificar si SOL-002 tiene cita asignada o figura en lista de espera.",
            "motivo": "La solicitud documenta el cambio solicitado y falta confirmar su resultado.",
            "evidencia": ["CIT-003", "SOL-002"], "referencias": ["P3-A3"]}
    return base | cambios


def sobre(prop=None, estado="ok", version="1.0") -> dict:
    """Sobre de resultado v1 de Bernardo (bernardo/contratos/v1/resultado.schema.json)."""
    return {"version_contrato": version, "id_ejecucion": "6f1c2d9e-0b7a-4c3e-9a51-2f8d4e6b7c10",
            "estado": estado, "propuesta": propuesta() if prop is None and estado == "ok" else prop,
            "error": None if estado == "ok" else {"codigo": "salida_invalida", "mensaje": "sin detalle"},
            "auditoria": {"consultas": [], "referencias_recuperadas": ["P3-A3"],
                          "validacion_salida": "aceptada" if estado == "ok" else "rechazada"}}


class Base(unittest.TestCase):
    def setUp(self):
        warnings.simplefilter("ignore")
        logging.disable(logging.CRITICAL)
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = Path(self.tmp.name) / "prueba.db"
        self.conn = db.conectar(self.ruta)
        cargar_registros(self.conn)
        manual = Path(self.tmp.name) / "manual.json"
        manual.write_text(json.dumps({"documento": "Manual de prueba", "procedimiento": 3, "fragmentos": [
            {"id": "P3-A3", "actividad": 3}, {"id": "P3-A4", "actividad": 4}]}), encoding="utf-8")
        self._entorno = {k: os.environ.get(k) for k in ("MANUAL_BERNARDO", "REVISION_DB")}
        os.environ["MANUAL_BERNARDO"] = str(manual)

    def tearDown(self):
        self.conn.close()
        for k, v in self._entorno.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.tmp.cleanup()

    def recibir(self, datos):
        r = flujo.recibir_caso(self.conn, datos)
        if r["resultado"] == "en_revision":
            r["resultado"] = flujo.guardar_revision(self.conn, r["id_caso"], REVISION_DE_PRUEBA)["resultado"]
        return r


class Adaptador(Base):
    def test_traduce_la_propuesta_de_bernardo(self):
        c = adaptador.normalizar(sobre())
        self.assertEqual(c["decision"], "proponer_tarea")
        self.assertEqual(c["accion"], "verificar_cita")   # mapeo explícito del integrador
        self.assertEqual(c["registro_objetivo"], {"tipo": "seguimiento", "id": "SEG-002"})
        self.assertEqual(c["evidencia"], [{"tipo": "cita", "id": "CIT-003"}, {"tipo": "solicitud", "id": "SOL-002"}])
        self.assertIn("SOL-002", c["descripcion_accion"])
        self.assertEqual(c["referencia_manual"]["seccion"], "P3-A3 (procedimiento 3, actividad 3)")
        self.assertEqual(c["referencia_manual"]["notas"], [])
        self.assertTrue(c["referencia_manual"]["verificada"])   # P3-A3 está en el catálogo
        self.assertFalse(adaptador.normalizar(propuesta(referencias=["P9-X"]))["referencia_manual"]["verificada"])

    def test_ubica_cada_apartado_y_conserva_las_notas_del_catalogo(self):
        # Catálogo con apartados de varios procedimientos, como el de Bernardo desde el 2026-12-01.
        (Path(self.tmp.name) / "manual.json").write_text(json.dumps({"documento": "Manual de prueba", "fragmentos": [
            {"id": "P3-A3", "procedimiento": 3, "seccion": "4.0", "hoja": 4, "actividad": 3},
            {"id": "P3-POL9", "procedimiento": 3, "seccion": "3.0", "hoja": 3, "politica": 9,
             "nota": "Solo dice qué puesto programa el regreso."},
            {"id": "P4-G73", "procedimiento": 4, "seccion": "7.0", "hoja": 7, "glosario": "7.3"}]}), encoding="utf-8")
        ref = adaptador.normalizar(propuesta(referencias=["P3-POL9", "P4-G73", "P3-A3"]))["referencia_manual"]
        self.assertEqual(ref["seccion"], "P3-POL9 (procedimiento 3, política 9, hoja 3); "
                                         "P4-G73 (procedimiento 4, glosario 7.3, hoja 7); "
                                         "P3-A3 (procedimiento 3, actividad 3, hoja 4)")
        self.assertEqual(ref["notas"], ["P3-POL9: Solo dice qué puesto programa el regreso."])
        self.assertTrue(ref["verificada"])
        # Una referencia que no es texto no rompe el adaptador: queda sin verificar.
        self.assertFalse(adaptador.normalizar(propuesta(referencias=[["P3-A3"]]))["referencia_manual"]["verificada"])

    def test_la_persona_ve_el_apartado_citado_y_su_alcance_antes_de_aprobar(self):
        (Path(self.tmp.name) / "manual.json").write_text(json.dumps({"documento": "Manual de prueba", "fragmentos": [
            {"id": "P3-A3", "procedimiento": 3, "seccion": "4.0", "hoja": 4, "actividad": 3,
             "nota": "Comentario de prueba sobre el alcance."}]}), encoding="utf-8")
        self.assertEqual(self.recibir(sobre())["resultado"], "pendiente_aprobacion")
        texto, errores = herramientas.solicitud_de_aprobacion(self.conn, "CASO-B01")
        self.assertEqual(errores, [])
        self.assertIn("Apartado del manual que cita el agente 2: P3-A3 (procedimiento 3, actividad 3, hoja 4)", texto)
        self.assertIn("  ! Alcance del apartado citado P3-A3: Comentario de prueba sobre el alcance.", texto)

    def test_no_inventa_accion_ni_objetivo_del_contrato_v1(self):
        for campo in ("accion", "registro_objetivo"):
            p = propuesta()
            p.pop(campo)
            with self.assertRaises(adaptador.NoEsPropuesta):
                adaptador.normalizar(sobre(p))

    def test_usa_accion_y_registro_objetivo_si_bernardo_los_manda(self):
        c = adaptador.normalizar(propuesta(accion="verificar_cita",
                                           registro_objetivo={"tipo": "solicitud", "id": "SOL-002"}))
        self.assertEqual(c["registro_objetivo"], {"tipo": "solicitud", "id": "SOL-002"})

    def test_cerrar_sin_pendiente_es_cerrar_sin_tarea(self):
        c = adaptador.normalizar(propuesta(decision="cerrar_sin_pendiente", accion_propuesta=None))
        self.assertEqual((c["decision"], c["accion"], c["registro_objetivo"]), ("cerrar_sin_tarea", None, None))

    def test_rechaza_sobres_que_no_terminaron_bien_o_de_otra_version(self):
        with self.assertRaises(adaptador.NoEsPropuesta):
            adaptador.normalizar(sobre(estado="revision_tecnica", prop=propuesta(decision="revision_humana")))
        with self.assertRaises(adaptador.NoEsPropuesta):
            adaptador.normalizar(sobre(version="3.0"))

    def test_un_caso_propio_pasa_sin_cambios(self):
        self.assertEqual(adaptador.normalizar(caso("CASO-002")), caso("CASO-002"))


class FlujoConBernardo(Base):
    def test_aprobada_crea_la_tarea_con_la_descripcion_de_bernardo(self):
        self.assertEqual(self.recibir(sobre())["resultado"], "pendiente_aprobacion")
        r = flujo.decidir(self.conn, "CASO-B01", True, PERSONA)
        self.assertEqual(r["resultado"], "aprobada")
        tarea = r["tarea"]
        self.assertEqual((tarea["accion"], tarea["tipo_objetivo"], tarea["id_objetivo"]),
                         ("verificar_cita", "seguimiento", "SEG-002"))
        self.assertIn("lista de espera", tarea["descripcion"])

    def test_dos_verificaciones_del_mismo_seguimiento_son_duplicadas(self):
        self.recibir(sobre())
        flujo.decidir(self.conn, "CASO-B01", True, PERSONA)
        r = flujo.recibir_caso(self.conn, caso("CASO-002"))   # verificar_cita sobre SOL-002, mismo seguimiento
        self.assertEqual(r["resultado"], "bloqueada")
        self.assertIn("Duplicada", r["errores"][0])

    def test_innecesaria_tambien_con_el_formato_de_bernardo(self):
        p = propuesta(id_caso="CASO-B02", id_paciente="P-004", id_seguimiento="SEG-004", evidencia=["CIT-005"], registro_objetivo={"tipo": "seguimiento", "id": "SEG-004"})
        r = flujo.recibir_caso(self.conn, sobre(p))
        self.assertEqual(r["resultado"], "bloqueada")
        self.assertIn("Innecesaria", r["errores"][0])

    def test_revision_humana_no_admite_tarea(self):
        p = propuesta(decision="revision_humana", accion_propuesta=None, evidencia=[], referencias=[])
        self.assertEqual(flujo.recibir_caso(self.conn, sobre(p))["resultado"], "revision_humana")
        self.assertEqual(flujo.decidir(self.conn, "CASO-B01", True, PERSONA)["resultado"], "no_admite_decision")
        self.assertEqual(flujo.tareas(self.conn), [])

    def test_antecedentes_como_evidencia(self):
        self.conn.executemany(
            "INSERT INTO antecedentes (id_antecedente, id_paciente, fecha, servicio, tipo_atencion, origen) "
            "VALUES (?, ?, '2026-10-21', 'Reumatología', 'consulta', 'generado')",
            [("ANT-00001", "P-002"), ("ANT-00002", "P-001")])
        bien = flujo.recibir_caso(self.conn, sobre(propuesta(evidencia=["CIT-003", "SOL-002", "ANT-00001"])))
        self.assertEqual(bien["resultado"], "en_revision")
        ajeno = flujo.recibir_caso(self.conn, sobre(propuesta(id_caso="CASO-B03", evidencia=["ANT-00002"])))
        self.assertEqual(ajeno["resultado"], "bloqueada")
        self.assertIn("pertenece a P-001", ajeno["errores"][0])

    def test_prefijo_desconocido_es_formato_invalido(self):
        r = flujo.recibir_caso(self.conn, sobre(propuesta(evidencia=["AT-003"])))
        self.assertEqual(r["resultado"], "formato_invalido")

    def test_sobre_que_no_termino_bien_no_se_guarda(self):
        r = flujo.recibir_caso(self.conn, sobre(estado="error_ejecucion", prop=None))
        self.assertEqual(r["resultado"], "no_revisable")
        self.assertEqual(flujo.casos(self.conn), [])


class Reintentos(Base):
    def test_un_reintento_sustituye_al_caso_que_nadie_ha_decidido(self):
        flujo.recibir_caso(self.conn, sobre())   # queda en_revision
        r = flujo.recibir_caso(self.conn, sobre(propuesta(motivo="Texto nuevo del reintento.")))
        self.assertEqual(r["resultado"], "en_revision")
        self.assertIn("Sustituye", r["reemplazo"])
        self.assertEqual(len(flujo.casos(self.conn)), 1)
        eventos = [f["evento"] for f in self.conn.execute("SELECT evento FROM bitacora WHERE id_caso = 'CASO-B01'")]
        self.assertIn("reemplazado:en_revision", eventos)

    def test_no_sustituye_si_una_persona_lo_tiene_o_ya_decidio(self):
        self.recibir(sobre())   # pendiente_aprobacion
        cambio = sobre(propuesta(motivo="Texto nuevo del reintento."))
        self.assertEqual(flujo.recibir_caso(self.conn, cambio)["resultado"], "conflicto")
        flujo.decidir(self.conn, "CASO-B01", False, PERSONA, "No procede.")
        self.assertEqual(flujo.recibir_caso(self.conn, cambio)["resultado"], "conflicto")


class BaseAnterior(unittest.TestCase):
    def test_actualiza_las_tablas_sin_perder_filas(self):
        """La base del proyecto trae tablas de una versión anterior; se actualizan solas."""
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "vieja.db"
            viejo = (db.ESQUEMA.replace("'revision_humana', ", "")
                     .replace("    descripcion    TEXT,                   -- texto de la acción que escribió el agente 2\n", ""))
            c = sqlite3.connect(ruta)
            c.executescript(viejo)
            c.execute("INSERT INTO tareas (id_caso, id_paciente, id_seguimiento, accion, tipo_objetivo, "
                      "id_objetivo, creada_en, aprobada_por) VALUES ('HIST-1', 'P-1', 'S-1', 'verificar_cita', "
                      "'cita', 'C-1', '2026-01-01', 'x')")
            c.commit()
            c.close()
            conn = db.conectar(ruta)
            sql = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'casos'").fetchone()["sql"]
            self.assertIn("revision_humana", sql)
            self.assertEqual(conn.execute("SELECT count(*) FROM tareas").fetchone()[0], 1)
            conn.close()


class FuncionDeEntrada(Base):
    """revisar_propuesta con un modelo que sigue un guion: lo que haría el código que une los agentes."""
    GUION = [("recibir_caso", {"caso": ""}),
             ("citas_del_seguimiento", {"id_caso": "CASO-B01"}),
             ("tareas_abiertas_del_paciente", {"id_caso": "CASO-B01"}),
             ("registrar_revision", {"id_caso": "CASO-B01", "veredicto": "coherente",
                                     "razones": ["SOL-002 sigue pendiente y no hay cita confirmada."],
                                     "advertencias": []}),
             ("registrar_tarea", {"id_caso": "CASO-B01"}), "Listo."]

    def revisar(self, entrada, **opciones):
        from revision_agent.servicio import revisar_propuesta
        self.conn.close()
        try:
            return asyncio.run(revisar_propuesta(entrada, ruta_db=self.ruta, **opciones))
        finally:
            self.conn = db.conectar(self.ruta)

    def test_aprueba_y_crea_una_tarea(self):
        vistos = []
        def decidir(info):
            vistos.append(info)
            self.assertEqual(flujo.tareas(db.conectar(self.ruta)), [])   # nada escrito antes de decidir
            return {"aprobar": True, "persona": PERSONA, "comentario": ""}
        r = self.revisar(sobre(), decidir=decidir, modelo=ModeloGuion(pasos=self.GUION))
        self.assertEqual(r["estado"], "aprobada")
        self.assertEqual(r["tarea"]["aprobada_por"], PERSONA)
        self.assertIn("lista de espera", vistos[0]["texto"])
        self.assertEqual(r["revision"]["veredicto"], "coherente")
        self.assertIn("registrar_tarea", r["auditoria"]["herramientas"])

    def test_aprobacion_ambigua_no_escribe(self):
        for valor in ("false", "true", 1, None):
            r = self.revisar(sobre(), decidir=lambda info: {"aprobar": valor, "persona": PERSONA},
                             modelo=ModeloGuion(pasos=self.GUION))
            self.assertEqual(r["estado"], "error_ejecucion")
            self.assertEqual(flujo.tareas(self.conn), [])

    def test_dos_bases_concurrentes_permanecen_aisladas(self):
        from revision_agent.servicio import revisar_propuesta
        otra = Path(self.tmp.name) / "otra.db"
        c = db.conectar(otra)
        cargar_registros(c)
        c.close()
        entorno = os.environ.get("REVISION_DB")
        async def ejecutar():
            return await asyncio.gather(*[
                revisar_propuesta(sobre(), ruta_db=ruta, modelo=ModeloGuion(pasos=self.GUION),
                    decidir=lambda info: {"aprobar": True, "persona": PERSONA})
                for ruta in (self.ruta, otra)])
        resultados = asyncio.run(ejecutar())
        self.assertEqual([r["estado"] for r in resultados], ["aprobada", "aprobada"])
        self.assertEqual(os.environ.get("REVISION_DB"), entorno)
        for ruta in (self.ruta, otra):
            c = db.conectar(ruta)
            self.assertEqual(len(flujo.tareas(c)), 1)
            c.close()

    def test_rechazo_no_escribe(self):
        r = self.revisar(sobre(), decidir=lambda info: {"aprobar": False, "persona": PERSONA},
                         modelo=ModeloGuion(pasos=self.GUION))
        self.assertEqual((r["estado"], r["tarea"]), ("rechazada", None))
        self.assertEqual(flujo.tareas(self.conn), [])

    def test_sin_decision_queda_pendiente_y_se_decide_despues(self):
        from revision_agent.servicio import decidir_caso
        r = self.revisar(sobre(), modelo=ModeloGuion(pasos=self.GUION))
        self.assertEqual((r["estado"], r["tarea"]), ("pendiente_aprobacion", None))
        self.assertEqual(decidir_caso("CASO-B01", True, PERSONA, ruta_db=self.ruta)["resultado"], "aprobada")

    def test_un_sobre_que_no_termino_bien_no_llama_al_modelo(self):
        r = self.revisar(sobre(estado="revision_tecnica", prop=propuesta(decision="revision_humana")),
                         modelo=ModeloGuion(pasos=[]))
        self.assertEqual(r["estado"], "no_revisable")
        self.assertEqual(r["auditoria"]["herramientas"], [])

    def test_tiempo_limite(self):
        class ModeloLento(ModeloGuion):
            async def generate_content_async(self, llm_request, stream=False):
                await asyncio.sleep(5)
                yield  # pragma: no cover
        r = self.revisar(sobre(), modelo=ModeloLento(), tiempo_limite=0.5)
        self.assertEqual(r["estado"], "error_ejecucion")
        self.assertEqual(flujo.tareas(self.conn), [])


if __name__ == "__main__":
    unittest.main()
