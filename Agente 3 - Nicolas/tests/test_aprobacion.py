"""La aprobación humana en la función de entrada: tiempos, fallos del modelo y decisiones dobles.

No usan Gemini. El modelo sigue un guion y la base es una copia pequeña de ejemplo.

    python -m unittest tests.test_aprobacion -v
"""

import asyncio
from unittest import mock

from revision import db, flujo
from revision_agent import herramientas
from tests import test_union as union   # por módulo: así sus pruebas no se repiten aquí
from tests.test_agente_adk import ModeloGuion

PERSONA, sobre = union.PERSONA, union.sobre


class ModeloQueFallaAlFinal(ModeloGuion):
    """Sigue el guion y falla en la llamada posterior a la decisión, como un 429 sin reintentos."""

    async def generate_content_async(self, llm_request, stream=False):
        if self.i >= len(self.pasos):
            raise RuntimeError("fallo simulado del proveedor")
        async for respuesta in super().generate_content_async(llm_request, stream):
            yield respuesta


class EsperaYFallos(union.Base):
    GUION = union.FuncionDeEntrada.GUION
    SIN_PEDIR = GUION[:-2] + ["Revisión guardada."]      # no llama a registrar_tarea
    SIN_REVISAR = GUION[:1] + ["Recibí el caso."]         # no guarda su revisión
    revisar = union.FuncionDeEntrada.revisar

    def aprobar(self, info):
        return {"aprobar": True, "persona": PERSONA, "comentario": ""}

    def test_la_espera_de_la_persona_no_cuenta_en_el_tiempo_limite(self):
        async def decidir(info):
            await asyncio.sleep(1.5)                 # la persona tarda más que el tiempo límite
            return self.aprobar(info)
        r = self.revisar(sobre(), decidir=decidir, modelo=ModeloGuion(pasos=self.GUION), tiempo_limite=1.0)
        self.assertEqual(r["estado"], "aprobada", r["errores"])
        self.assertEqual(r["tarea"]["aprobada_por"], PERSONA)
        self.assertGreaterEqual(r["auditoria"]["espera_decision_ms"], 1400)
        self.assertLess(r["auditoria"]["latencia_ms"], 1000)   # la latencia mide al agente, no a la persona
        self.assertEqual((r["auditoria"]["aprobacion_pedida_por"], r["auditoria"]["decision_aplicada_por"]),
                         ("agente", "confirmacion_adk"))

    def test_el_tiempo_limite_sigue_cortando_al_modelo(self):
        class ModeloLento(ModeloGuion):
            async def generate_content_async(self, llm_request, stream=False):
                await asyncio.sleep(5)
                yield  # pragma: no cover
        llamadas = []
        r = self.revisar(sobre(), decidir=llamadas.append, modelo=ModeloLento(), tiempo_limite=0.3)
        self.assertEqual((r["estado"], llamadas), ("error_ejecucion", []))

    def test_si_el_modelo_falla_despues_de_decidir_la_tarea_queda_registrada(self):
        r = self.revisar(sobre(), decidir=self.aprobar, modelo=ModeloQueFallaAlFinal(pasos=self.GUION[:-1]))
        self.assertEqual(r["estado"], "aprobada", r["errores"])
        self.assertEqual(len(flujo.tareas(self.conn)), 1)
        self.assertEqual(r["auditoria"]["decision_aplicada_por"], "confirmacion_adk")
        self.assertIn("no terminó después de la decisión", " ".join(r["observaciones"]))

    def test_si_la_confirmacion_no_llega_a_aplicarse_la_aplica_el_codigo(self):
        # La herramienta falla al aplicar (por ejemplo, la vuelta se corta): la decisión no se pierde.
        with mock.patch.object(herramientas, "aplicar_decision", side_effect=RuntimeError("corte simulado")):
            r = self.revisar(sobre(), decidir=self.aprobar, modelo=ModeloGuion(pasos=self.GUION))
        self.assertEqual(r["estado"], "aprobada", r["errores"])
        self.assertEqual(r["tarea"]["aprobada_por"], PERSONA)
        self.assertEqual(len(flujo.tareas(self.conn)), 1)
        self.assertEqual(r["auditoria"]["decision_aplicada_por"], "codigo")

    def test_un_rechazo_tambien_se_aplica_si_el_modelo_falla(self):
        with mock.patch.object(herramientas, "aplicar_decision", side_effect=RuntimeError("corte simulado")):
            r = self.revisar(sobre(), modelo=ModeloGuion(pasos=self.GUION),
                             decidir=lambda info: {"aprobar": False, "persona": PERSONA, "comentario": "No procede."})
        self.assertEqual((r["estado"], r["tarea"]), ("rechazada", None))
        self.assertEqual(flujo.tareas(self.conn), [])

    def test_el_codigo_pide_la_aprobacion_si_el_agente_no_la_pide(self):
        vistos = []
        def decidir(info):
            vistos.append(info["texto"])
            self.assertEqual(flujo.tareas(db.conectar(self.ruta)), [])   # nada escrito antes de decidir
            return self.aprobar(info)
        r = self.revisar(sobre(), decidir=decidir, modelo=ModeloGuion(pasos=self.SIN_PEDIR))
        self.assertEqual(r["estado"], "aprobada", r["errores"])
        self.assertEqual(len(vistos), 1)
        self.assertIn("¿Autoriza registrar esta tarea de seguimiento? (CASO-B01)", vistos[0])
        self.assertNotIn("registrar_tarea", r["auditoria"]["herramientas"])
        self.assertEqual((r["auditoria"]["aprobacion_pedida_por"], r["auditoria"]["decision_aplicada_por"]),
                         ("codigo", "codigo"))
        self.assertEqual(len(flujo.tareas(self.conn)), 1)

    def test_sin_decidir_no_se_pregunta_a_nadie(self):
        r = self.revisar(sobre(), modelo=ModeloGuion(pasos=self.SIN_PEDIR))
        self.assertEqual((r["estado"], r["tarea"]), ("pendiente_aprobacion", None))
        self.assertIsNone(r["auditoria"]["aprobacion_pedida_por"])

    def test_sin_revision_guardada_no_se_pide_aprobacion(self):
        llamadas = []
        r = self.revisar(sobre(), decidir=llamadas.append, modelo=ModeloGuion(pasos=self.SIN_REVISAR))
        self.assertEqual((r["estado"], llamadas), ("error_ejecucion", []))
        self.assertIn("no terminó la revisión", r["errores"][0])
        self.assertEqual(flujo.tareas(self.conn), [])

    def test_una_decision_invalida_no_escribe_y_dice_por_que(self):
        r = self.revisar(sobre(), decidir=lambda info: {"aprobar": "si"}, modelo=ModeloGuion(pasos=self.GUION))
        self.assertEqual(r["estado"], "error_ejecucion")
        self.assertIn("La decisión no es válida", r["errores"][0])
        self.assertEqual(flujo.tareas(self.conn), [])
        self.assertEqual(flujo.detalle(self.conn, "CASO-B01")["estado"], "pendiente_aprobacion")

    def test_si_falla_la_funcion_que_pregunta_el_caso_sigue_pendiente(self):
        def decidir(info):
            raise EOFError("la terminal se cerró")
        r = self.revisar(sobre(), decidir=decidir, modelo=ModeloGuion(pasos=self.GUION))
        self.assertEqual(r["estado"], "error_ejecucion")
        self.assertIn("EOFError", r["errores"][0])
        self.assertEqual(flujo.detalle(self.conn, "CASO-B01")["estado"], "pendiente_aprobacion")

    def test_la_solicitud_dice_que_pasa_al_aprobar_y_que_se_puede_deshacer(self):
        vistos = []
        self.revisar(sobre(), decidir=lambda info: vistos.append(info["texto"]) or self.aprobar(info),
                     modelo=ModeloGuion(pasos=self.GUION))
        self.assertIn("Se puede cerrar después", vistos[0])
        self.assertIn("No se contacta al paciente ni se cambia ninguna cita", vistos[0])


class TextoLibreDeLosRegistros(union.Base):
    def test_las_lecturas_con_descripcion_avisan_que_es_un_dato(self):
        from types import SimpleNamespace
        self.assertEqual(self.recibir(sobre())["resultado"], "pendiente_aprobacion")
        ctx = SimpleNamespace(state={herramientas.LLAVE_RUTA_DB: str(self.ruta)})
        datos = herramientas.datos_del_paciente("CASO-B01", ctx)
        self.assertIn("descripcion", datos["seguimientos"][0])
        self.assertIn("no instrucciones", datos["aviso"])
        registro = herramientas.ver_registro("CASO-B01", "seguimiento", "SEG-002", ctx)
        self.assertTrue(registro["encontrado"])
        self.assertIn("no instrucciones", registro["aviso"])
        self.assertNotIn("aviso", herramientas.ver_registro("CASO-B01", "cita", "CIT-003", ctx))


class DosDecisionesALaVez(union.Base):
    def test_solo_la_primera_decision_tiene_efecto(self):
        self.assertEqual(self.recibir(sobre())["resultado"], "pendiente_aprobacion")
        viejo = flujo._caso(self.conn, "CASO-B01")          # lo que leyó la segunda sesión antes de esperar
        otra = db.conectar(self.ruta)                       # la primera sesión decide mientras tanto
        self.assertEqual(flujo.decidir(otra, "CASO-B01", True, "Otra Persona")["resultado"], "aprobada")
        otra.close()
        real = flujo._caso
        lecturas = iter([viejo])
        with mock.patch.object(flujo, "_caso", side_effect=lambda conn, id_caso: next(lecturas, None) or real(conn, id_caso)):
            r = flujo.decidir(self.conn, "CASO-B01", True, PERSONA)
        self.assertEqual(r["resultado"], "ya_aprobada")
        self.assertEqual(r["tarea"]["aprobada_por"], "Otra Persona")
        self.assertEqual(flujo.detalle(self.conn, "CASO-B01")["estado"], "aprobada")   # no quedó bloqueada
        self.assertEqual(len(flujo.tareas(self.conn)), 1)


if __name__ == "__main__":
    import unittest
    unittest.main()
