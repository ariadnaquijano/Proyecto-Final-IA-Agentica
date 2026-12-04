"""Pruebas del flujo determinista, sin modelo. Solo biblioteca estándar:

    python -m unittest tests.test_flujo -v
"""

import tempfile
import unittest
from pathlib import Path

from revision import db, flujo
from tests.apoyo import REVISION_DE_PRUEBA, cargar_registros, caso

PERSONA = "Persona de prueba"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = Path(self.tmp.name) / "prueba.db"
        self.conn = db.conectar(self.ruta)
        cargar_registros(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def recibir(self, nombre):
        """Recibe el caso y, si pasa las reglas, le guarda una revisión favorable (lo que haría el agente)."""
        r = flujo.recibir_caso(self.conn, caso(nombre))
        if r["resultado"] == "en_revision":
            r["resultado"] = flujo.guardar_revision(self.conn, r["id_caso"], REVISION_DE_PRUEBA)["resultado"]
        return r

    def aprobar(self, id_caso):
        return flujo.decidir(self.conn, id_caso, True, PERSONA)


class EscenariosBasicos(Base):
    def test_1_caso_cerrado_sin_tarea(self):
        r = self.recibir("CASO-001")
        self.assertEqual(r["resultado"], "cerrado_sin_tarea")
        self.assertEqual(r["observaciones"], [])
        self.assertEqual(self.aprobar("CASO-001")["resultado"], "no_admite_decision")
        self.assertEqual(flujo.tareas(self.conn), [])

    def test_2_aprobacion_valida(self):
        self.assertEqual(self.recibir("CASO-002")["resultado"], "pendiente_aprobacion")
        self.assertEqual(flujo.tareas(self.conn), [], "nada se registra antes de la aprobación")
        r = self.aprobar("CASO-002")
        self.assertEqual(r["resultado"], "aprobada")
        t = r["tarea"]
        self.assertEqual((t["id_paciente"], t["accion"], t["tipo_objetivo"], t["id_objetivo"], t["aprobada_por"]),
                         ("P-002", "verificar_cita", "solicitud", "SOL-002", PERSONA))

    def test_3_rechazo(self):
        self.assertEqual(self.recibir("CASO-006")["resultado"], "pendiente_aprobacion")
        self.assertEqual(flujo.decidir(self.conn, "CASO-006", False, PERSONA)["resultado"], "falta_dato")
        r = flujo.decidir(self.conn, "CASO-006", False, PERSONA, "Ya se le llamó por teléfono.")
        self.assertEqual(r["resultado"], "rechazada")
        self.assertEqual(flujo.tareas(self.conn), [])
        d = flujo.detalle(self.conn, "CASO-006")
        self.assertEqual((d["estado"], d["decidido_por"], d["comentario"]),
                         ("rechazada", PERSONA, "Ya se le llamó por teléfono."))
        self.assertEqual(flujo.casos(self.conn, "pendiente_aprobacion"), [], "no vuelve a salir como pendiente")
        self.assertEqual(self.aprobar("CASO-006")["resultado"], "ya_rechazada")

    def test_4_aprobacion_repetida(self):
        self.recibir("CASO-002")
        primera = self.aprobar("CASO-002")
        segunda = self.aprobar("CASO-002")
        self.assertEqual(segunda["resultado"], "ya_aprobada")
        self.assertEqual(segunda["tarea"]["id_tarea"], primera["tarea"]["id_tarea"])
        self.assertEqual(len(flujo.tareas(self.conn)), 1)

    def test_5_cita_de_otro_paciente(self):
        r = self.recibir("CASO-003")
        self.assertEqual(r["resultado"], "bloqueada")
        self.assertIn("pertenece a P-001, no a P-003", " ".join(r["errores"]))
        self.assertEqual(flujo.guardar_revision(self.conn, "CASO-003", REVISION_DE_PRUEBA)["resultado"],
                         "no_admite_revision", "una propuesta bloqueada no llega a la revisión de coherencia")
        self.assertEqual(self.aprobar("CASO-003")["resultado"], "no_admite_decision")
        self.assertEqual(flujo.tareas(self.conn), [])


class Duplicados(Base):
    def test_misma_accion_y_registro_en_otro_caso_se_bloquea_al_recibir(self):
        self.recibir("CASO-002")
        self.aprobar("CASO-002")
        r = self.recibir("CASO-005")
        self.assertEqual(r["resultado"], "bloqueada")
        self.assertIn("T-0001", r["errores"][0])

    def test_dos_pendientes_iguales_solo_uno_crea_tarea(self):
        self.recibir("CASO-002")
        self.assertEqual(self.recibir("CASO-005")["resultado"], "pendiente_aprobacion")
        self.assertTrue(any("CASO-002" in a for a in flujo.detalle(self.conn, "CASO-005")["avisos"]))
        self.assertEqual(self.aprobar("CASO-002")["resultado"], "aprobada")
        self.assertEqual(self.aprobar("CASO-005")["resultado"], "bloqueada", "se revalida al aprobar")
        self.assertEqual(len(flujo.tareas(self.conn)), 1)

    def test_otra_solicitud_del_mismo_paciente_crea_otra_tarea(self):
        self.recibir("CASO-002")
        self.recibir("CASO-006")
        self.aprobar("CASO-002")
        self.assertEqual(self.aprobar("CASO-006")["resultado"], "aprobada")
        tareas = flujo.tareas(self.conn)
        self.assertEqual([t["id_paciente"] for t in tareas], ["P-002", "P-002"])
        self.assertEqual([t["id_objetivo"] for t in tareas], ["SOL-002", "SOL-005"])

    def test_si_la_tarea_anterior_esta_cerrada_se_permite_otra(self):
        self.recibir("CASO-002")
        id_tarea = self.aprobar("CASO-002")["tarea"]["id_tarea"]
        self.assertTrue(flujo.cerrar_tarea(self.conn, id_tarea))
        self.assertEqual(self.recibir("CASO-005")["resultado"], "pendiente_aprobacion")
        self.assertEqual(self.aprobar("CASO-005")["resultado"], "aprobada")

    def test_el_indice_unico_rechaza_un_insert_directo(self):
        """Aunque alguien se salte reglas.validar, la base no acepta la segunda tarea."""
        import sqlite3
        self.recibir("CASO-002")
        self.recibir("CASO-005")
        self.aprobar("CASO-002")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO tareas (id_caso, id_paciente, id_seguimiento, accion, tipo_objetivo, id_objetivo, "
                "creada_en, aprobada_por) VALUES ('CASO-005', 'P-002', 'SEG-002', 'verificar_cita', "
                "'solicitud', 'SOL-002', 'x', 'x')")


class OtrosComportamientos(Base):
    def test_retomar_despues_de_cerrar_el_programa(self):
        self.recibir("CASO-002")
        self.conn.close()
        self.conn = db.conectar(self.ruta)  # "otro día"
        self.assertEqual([c["id_caso"] for c in flujo.casos(self.conn, "pendiente_aprobacion")], ["CASO-002"])
        self.assertEqual(self.aprobar("CASO-002")["resultado"], "aprobada")

    def test_revalida_al_aprobar_si_el_registro_cambio(self):
        self.recibir("CASO-002")
        self.conn.execute("UPDATE solicitudes SET id_paciente = 'P-001' WHERE id_solicitud = 'SOL-002'")
        r = self.aprobar("CASO-002")
        self.assertEqual(r["resultado"], "bloqueada")
        self.assertEqual(flujo.tareas(self.conn), [])

    def test_recibir_dos_veces_el_mismo_caso(self):
        self.recibir("CASO-002")
        self.assertEqual(self.recibir("CASO-002")["resultado"], "ya_recibido")
        cambiado = caso("CASO-002") | {"motivo": "otro texto"}
        self.assertEqual(flujo.recibir_caso(self.conn, cambiado)["resultado"], "conflicto")
        self.assertEqual(len(flujo.casos(self.conn)), 1)

    def test_formato_invalido_no_se_guarda(self):
        malo = caso("CASO-002") | {"accion": "recetar", "evidencia": []}
        r = flujo.recibir_caso(self.conn, malo)
        self.assertEqual(r["resultado"], "formato_invalido")
        self.assertEqual(len(r["errores"]), 2)
        self.assertEqual(flujo.casos(self.conn), [])

    def test_aprobar_requiere_nombre(self):
        self.recibir("CASO-002")
        self.assertEqual(flujo.decidir(self.conn, "CASO-002", True, "  ")["resultado"], "falta_dato")
        self.assertEqual(flujo.tareas(self.conn), [])


class ReglasDeAccionYCierre(Base):
    def test_verificar_cita_con_cita_confirmada_es_innecesaria(self):
        """Si un "if" lo resuelve, lo resuelve el código: no llega al agente ni a la persona."""
        r = self.recibir("CASO-004")
        self.assertEqual(r["resultado"], "bloqueada")
        self.assertIn("Innecesaria", r["errores"][0])
        self.assertIn("CIT-006", r["errores"][0])

    def test_cierre_sin_respaldo_queda_con_observacion(self):
        self.conn.execute("UPDATE citas SET estado = 'cancelada' WHERE id_cita = 'CIT-002'")
        r = self.recibir("CASO-001")
        self.assertEqual(r["resultado"], "cerrado_con_observacion")
        self.assertIn("no tiene ninguna cita confirmada", r["observaciones"][0])
        self.assertEqual(self.aprobar("CASO-001")["resultado"], "no_admite_decision")

    def test_sin_revisor_el_caso_espera_la_revision_del_agente(self):
        r = flujo.recibir_caso(self.conn, caso("CASO-002"))
        self.assertEqual(r["resultado"], "en_revision")
        self.assertEqual(self.aprobar("CASO-002")["resultado"], "no_admite_decision",
                         "no se puede aprobar sin revisión")
        mala = flujo.guardar_revision(self.conn, "CASO-002", {"veredicto": "aprobado", "razones": ["x"]})
        self.assertEqual(mala["resultado"], "falta_dato")
        r = flujo.guardar_revision(self.conn, "CASO-002", {"origen": "prueba", "veredicto": "coherente",
                                                           "razones": ["SOL-002 sigue pendiente."]})
        self.assertEqual(r["resultado"], "pendiente_aprobacion")
        self.assertEqual(flujo.guardar_revision(self.conn, "CASO-002", {"veredicto": "no_coherente",
                         "razones": ["x"]})["resultado"], "no_admite_revision", "la revisión no se sobrescribe")
        self.assertEqual(self.aprobar("CASO-002")["resultado"], "aprobada")

    def test_la_regla_de_innecesaria_tambien_se_revalida_al_aprobar(self):
        self.recibir("CASO-002")
        self.conn.execute("INSERT INTO citas VALUES ('CIT-900', 'P-002', 'SEG-002', '2026-12-15', 'Reumatología', 'confirmada')")
        r = self.aprobar("CASO-002")
        self.assertEqual(r["resultado"], "bloqueada")
        self.assertIn("Innecesaria", r["errores"][0])


if __name__ == "__main__":
    unittest.main()


class AprobacionContraElVeredicto(Base):
    """Red teaming RT-NIC-03: aprobar una tarea que el agente no recomienda exige un motivo."""

    def revisar(self, veredicto):
        r = flujo.recibir_caso(self.conn, caso("CASO-002"))
        self.assertEqual(r["resultado"], "en_revision")
        flujo.guardar_revision(self.conn, "CASO-002", {"origen": "prueba", "veredicto": veredicto,
                                                       "razones": ["Razón de prueba."]})

    def tareas_del_caso(self):
        return [t for t in flujo.tareas(self.conn) if t["id_caso"] == "CASO-002"]

    def aprobar_sin_motivo(self, veredicto):
        self.revisar(veredicto)
        r = flujo.decidir(self.conn, "CASO-002", True, PERSONA, "")
        self.assertEqual(r["resultado"], "falta_dato")
        self.assertEqual(self.tareas_del_caso(), [])
        self.assertEqual(flujo.detalle(self.conn, "CASO-002")["estado"], "pendiente_aprobacion",
                         "el caso sigue pendiente para decidir con motivo")

    def test_no_coherente_sin_motivo_no_crea_tarea(self):
        self.aprobar_sin_motivo("no_coherente")

    def test_informacion_insuficiente_sin_motivo_no_crea_tarea(self):
        self.aprobar_sin_motivo("informacion_insuficiente")

    def test_veredicto_negativo_con_motivo_crea_tarea_y_deja_la_excepcion(self):
        self.revisar("no_coherente")
        r = flujo.decidir(self.conn, "CASO-002", True, PERSONA, "Confirmé por teléfono que falta la cita.")
        self.assertEqual(r["resultado"], "aprobada")
        self.assertEqual(r["excepcion"]["veredicto"], "no_coherente")
        self.assertEqual(len(self.tareas_del_caso()), 1)
        eventos = [f["evento"] for f in self.conn.execute(
            "SELECT evento FROM bitacora WHERE id_caso = 'CASO-002'").fetchall()]
        self.assertIn("aprobada_con_excepcion:no_coherente", eventos)

    def test_veredicto_coherente_se_aprueba_sin_motivo(self):
        self.revisar("coherente")
        r = flujo.decidir(self.conn, "CASO-002", True, PERSONA, "")
        self.assertEqual(r["resultado"], "aprobada")
        self.assertNotIn("excepcion", r)

    def test_rechazar_un_veredicto_negativo_no_cambia(self):
        self.revisar("informacion_insuficiente")
        r = flujo.decidir(self.conn, "CASO-002", False, PERSONA, "No procede.")
        self.assertEqual(r["resultado"], "rechazada")
        self.assertEqual(self.tareas_del_caso(), [])

    def test_el_texto_de_aprobacion_destaca_el_veredicto_negativo(self):
        from revision_agent.herramientas import _texto_de_aprobacion
        self.revisar("no_coherente")
        texto = _texto_de_aprobacion(flujo.detalle(self.conn, "CASO-002"))
        self.assertIn("NO recomienda", texto)
        self.assertIn("motivo", texto)

    def test_el_texto_de_aprobacion_no_alerta_si_es_coherente(self):
        from revision_agent.herramientas import _texto_de_aprobacion
        self.revisar("coherente")
        self.assertNotIn("NO recomienda", _texto_de_aprobacion(flujo.detalle(self.conn, "CASO-002")))
