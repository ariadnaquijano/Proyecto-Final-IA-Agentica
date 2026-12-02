"""El agente raíz (apps/equipo): carga como en `adk web`, corre la cadena y pide la aprobación.

Sin Gemini: el coordinador y los tres agentes siguen un guion.

    python -m unittest discover -s pruebas_equipo -v
"""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("EMBEDDINGS", "prueba")

from google.adk.cli.utils.agent_loader import AgentLoader
from google.adk.runners import InMemoryRunner
from google.genai import types

import flujo_equipo
from revision import db, flujo
from test_flujo import CASO, Modelo, modelos

APPS = flujo_equipo.RAIZ / "apps"
if str(APPS) not in sys.path:
    sys.path.insert(0, str(APPS))
from equipo import agent as coordinador

CONFIRMACION = "adk_request_confirmation"
GUION = [("buscar_seguimientos", {"id_paciente": CASO["id_paciente"], "id_seguimiento": ""}),
         ("procesar_seguimiento", {"id_paciente": CASO["id_paciente"], "id_seguimiento": CASO["id_seguimiento"]}),
         ("registrar_tarea", {"id_caso": CASO["id_caso"]}),
         "Resultado informado."]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ruta = Path(self.tmp.name) / "trabajo.db"
        for parche in (patch.dict(os.environ, {"EQUIPO_DB": str(self.ruta)}),
                       patch.object(coordinador, "nuevo_id_caso", lambda id_seguimiento: CASO["id_caso"])):
            parche.start()
            self.addCleanup(parche.stop)

    def tareas_del_caso(self):
        conn = db.conectar(self.ruta)
        try:
            return [t for t in flujo.tareas(conn) if t["id_caso"] == CASO["id_caso"]]
        finally:
            conn.close()

    def conversar(self, guion, decision=None, cadena=None):
        """Un turno del usuario y, si hay confirmación y `decision`, la respuesta de la persona."""
        async def correr():
            runner = InMemoryRunner(agent=coordinador.crear_coordinador(Modelo(pasos=guion)), app_name="equipo")
            sesion = await runner.session_service.create_session(app_name="equipo", user_id="persona")
            mensaje = types.Content(role="user", parts=[types.Part(text="Revisa al paciente P-0004")])
            visto = {"llamadas": [], "respuestas": {}, "pedidos": []}
            try:
                for _ in range(2):
                    pedidos = []
                    async for evento in runner.run_async(user_id="persona", session_id=sesion.id, new_message=mensaje):
                        for fc in evento.get_function_calls():
                            (pedidos if fc.name == CONFIRMACION else visto["llamadas"]).append(fc)
                        for fr in evento.get_function_responses():
                            visto["respuestas"][fr.name] = fr.response
                    visto["pedidos"] += pedidos
                    if not pedidos or decision is None:
                        break
                    self.assertEqual(self.tareas_del_caso(), [])        # nada escrito antes de decidir
                    mensaje = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
                        id=pedidos[0].id, name=CONFIRMACION, response=decision))])
            finally:
                await runner.close()
            return visto
        with patch.dict(coordinador.MODELOS_DE_PRUEBA, cadena or modelos()):
            return asyncio.run(correr())


class CargaComoAdkWeb(unittest.TestCase):
    def test_adk_encuentra_un_solo_agente_y_lo_carga(self):
        cargador = AgentLoader(str(APPS))
        self.assertEqual(cargador.list_agents(), ["equipo"])
        agente = cargador.load_agent("equipo")
        self.assertEqual(agente.name, "coordinador")
        self.assertEqual([getattr(t, "__name__", getattr(t, "name", "")) for t in agente.tools],
                         ["buscar_seguimientos", "procesar_seguimiento", "registrar_tarea", "casos_pendientes"])
        self.assertEqual(agente.model.retry_options.http_status_codes, [429, 503])
        for seccion in ("## ROL Y ALCANCE", "## HERRAMIENTAS", "## LÍMITES", "## FORMATO DE LA RESPUESTA", "## PRIORIDAD"):
            self.assertIn(seccion, agente.instruction)


class CadenaDesdeElCoordinador(Base):
    def test_corre_los_tres_agentes_y_la_persona_aprueba_en_la_confirmacion(self):
        visto = self.conversar(GUION, {"confirmed": True, "payload": {"aprobada_por": "Ana Revisora", "comentario": ""}})
        self.assertEqual([fc.name for fc in visto["llamadas"]],
                         ["buscar_seguimientos", "procesar_seguimiento", "registrar_tarea"])
        cadena = visto["respuestas"]["procesar_seguimiento"]
        self.assertEqual([a["agente"][0] for a in cadena["agentes"]], ["1", "2", "3"])
        self.assertEqual(cadena["agentes"][1]["accion"], "verificar_cita")
        self.assertIn("¿Autoriza registrar esta tarea de seguimiento?", visto["pedidos"][0].args["toolConfirmation"]["hint"])
        self.assertEqual(visto["respuestas"]["registrar_tarea"]["estado"], "aprobada")
        tareas = self.tareas_del_caso()
        self.assertEqual([(t["accion"], t["id_objetivo"], t["aprobada_por"]) for t in tareas],
                         [("verificar_cita", "SOL-2955", "Ana Revisora")])

    def test_sin_respuesta_de_la_persona_no_se_escribe_nada(self):
        visto = self.conversar(GUION)
        self.assertEqual(len(visto["pedidos"]), 1)
        self.assertEqual(visto["respuestas"]["procesar_seguimiento"]["estado"], "pendiente_aprobacion")
        self.assertEqual(self.tareas_del_caso(), [])

    def test_un_rechazo_no_escribe_y_queda_guardado(self):
        visto = self.conversar(GUION, {"confirmed": False, "payload": {"aprobada_por": "Ana Revisora", "comentario": "No procede."}})
        self.assertEqual(visto["respuestas"]["registrar_tarea"]["estado"], "rechazada")
        self.assertEqual(self.tareas_del_caso(), [])
        conn = db.conectar(self.ruta)
        try:
            d = flujo.detalle(conn, CASO["id_caso"])
        finally:
            conn.close()
        self.assertEqual((d["estado"], d["decidido_por"], d["comentario"]), ("rechazada", "Ana Revisora", "No procede."))

    def test_el_modelo_no_puede_registrar_sin_la_confirmacion(self):
        # El coordinador "decide" registrar de inmediato: la herramienta solo pide la confirmación.
        visto = self.conversar(GUION[1:])
        self.assertEqual(visto["respuestas"]["registrar_tarea"], {"estado": "esperando_aprobacion", "escritura": "ninguna"})
        self.assertEqual(self.tareas_del_caso(), [])

    def test_identificadores_que_no_corresponden_detienen_la_cadena(self):
        guion = [("procesar_seguimiento", {"id_paciente": "P-0001", "id_seguimiento": CASO["id_seguimiento"]}), "Informado."]
        cadena = self.conversar(guion)["respuestas"]["procesar_seguimiento"]
        self.assertEqual((cadena["estado"], cadena["detenida_en"]), ("error_entrada", "1. Revisión de seguimiento"))
        self.assertEqual(len(cadena["agentes"]), 1)
        self.assertIn("no pertenece", cadena["agentes"][0]["error"]["mensaje"])
        self.assertEqual(self.tareas_del_caso(), [])

    def test_si_falla_el_agente_3_el_coordinador_sabe_donde_se_detuvo(self):
        cadena = modelos()
        cadena["modelo_nicolas"] = Modelo(pasos=[("recibir_caso", {"caso": ""}), "Me detuve."])   # no guarda su revisión
        r = self.conversar(GUION[1:2] + ["Informado."], cadena=cadena)["respuestas"]["procesar_seguimiento"]
        self.assertEqual((r["estado"], r["detenida_en"]), ("error_ejecucion", "3. Revisión y automatización"))
        self.assertIn("no terminó la revisión", r["agentes"][2]["errores"][0])
        self.assertEqual(self.tareas_del_caso(), [])

    def test_un_fallo_inesperado_se_informa_sin_detalles_internos(self):
        async def falla(*a, **k):
            raise RuntimeError("ruta/secreta")
        with patch.object(flujo_equipo, "procesar_caso", falla):
            r = self.conversar(GUION[1:2] + ["Informado."])["respuestas"]["procesar_seguimiento"]
        self.assertIn("RuntimeError", r["error"])
        self.assertNotIn("secreta", r["error"])


class HerramientasDeLectura(Base):
    def test_buscar_seguimientos(self):
        ctx = SimpleNamespace(state={})
        por_paciente = coordinador.buscar_seguimientos("p-0004", "", ctx)["seguimientos"]
        self.assertIn(CASO["id_seguimiento"], [s["id_seguimiento"] for s in por_paciente])
        self.assertEqual({s["id_paciente"] for s in por_paciente}, {"P-0004"})
        self.assertEqual(set(por_paciente[0]), {"id_seguimiento", "id_paciente", "servicio"})   # sin texto libre
        por_seguimiento = coordinador.buscar_seguimientos("", "SEG-0004", ctx)["seguimientos"]
        self.assertEqual([s["id_paciente"] for s in por_seguimiento], ["P-0004"])
        self.assertTrue(coordinador.buscar_seguimientos("P-0004", "SEG-0004", ctx)["corresponden"])
        # Seguimiento de otro paciente: dice que no corresponde y no revela de quién es.
        ajeno = coordinador.buscar_seguimientos("P-0001", "SEG-0004", ctx)
        self.assertEqual((ajeno["corresponden"], ajeno["seguimientos"]), (False, []))
        self.assertNotIn("P-0004", json.dumps(ajeno))
        # CASO-D07: SEG-0029 es de P-0026 y la petición dice P-0007.
        d07 = coordinador.buscar_seguimientos("P-0007", "SEG-0029", ctx)
        self.assertEqual((d07["corresponden"], d07["seguimientos"]), (False, []))
        self.assertNotIn("P-0026", json.dumps(d07))
        self.assertIn("No se muestran datos de otros pacientes", d07["mensaje"])
        # Un seguimiento que no existe se ve igual: tampoco se revela si existe para otra persona.
        self.assertEqual(coordinador.buscar_seguimientos("P-0007", "SEG-9999", ctx)["seguimientos"], [])
        self.assertEqual(coordinador.buscar_seguimientos("P-9999", "", ctx)["seguimientos"], [])
        self.assertIn("error", coordinador.buscar_seguimientos("", " ", ctx))

    def test_casos_pendientes_lista_lo_que_espera_decision(self):
        ctx = SimpleNamespace(state={})
        self.assertEqual(coordinador.casos_pendientes(ctx), {"pendientes": []})
        self.conversar(GUION)
        pendientes = coordinador.casos_pendientes(ctx)["pendientes"]
        self.assertEqual([(p["id_caso"], p["accion"], p["id_objetivo"]) for p in pendientes],
                         [(CASO["id_caso"], "verificar_cita", "SOL-2955")])


if __name__ == "__main__":
    unittest.main()
