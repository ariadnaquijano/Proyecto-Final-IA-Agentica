"""Pruebas del agente en Google ADK con un modelo simulado.

El modelo simulado sigue un guion fijo de llamadas a herramientas. Así se prueba lo que no
depende del modelo: que las herramientas respeten las reglas aunque el modelo se salte pasos,
que nada se escriba antes de la aprobación y que el rechazo se respete. No gasta cuota.

    python -m unittest tests.test_agente_adk -v
"""

import json
import logging
import os
import tempfile
import unittest
import warnings
from pathlib import Path
from typing import AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types

from revision import db, flujo
from revision_agent.agent import root_agent
from tests.apoyo import DATOS, cargar_registros, caso

CONFIRMACION = "adk_request_confirmation"
LECTURAS = [("citas_del_seguimiento", {"id_caso": "CASO-002"}),
            ("tareas_abiertas_del_paciente", {"id_caso": "CASO-002"})]
REVISION = ("registrar_revision", {"id_caso": "CASO-002", "veredicto": "coherente",
                                   "razones": ["SOL-002 sigue pendiente y no hay cita confirmada."],
                                   "advertencias": []})


class ModeloGuion(BaseLlm):
    """Regresa, en orden, las llamadas a herramientas (nombre, args) o el texto del guion."""
    model: str = "guion"
    pasos: list = []
    i: int = 0

    async def generate_content_async(self, llm_request: LlmRequest, stream: bool = False
                                     ) -> AsyncGenerator[LlmResponse, None]:
        paso = self.pasos[self.i] if self.i < len(self.pasos) else "Fin del guion."
        self.i += 1
        if isinstance(paso, str):
            parte = types.Part(text=paso)
        else:
            parte = types.Part(function_call=types.FunctionCall(name=paso[0], args=paso[1]))
        yield LlmResponse(content=types.Content(role="model", parts=[parte]))


class Base(unittest.TestCase):
    def setUp(self):
        warnings.simplefilter("ignore")
        logging.disable(logging.CRITICAL)  # ADK avisa que el modelo simulado no reporta tokens
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = Path(self.tmp.name) / "prueba.db"
        conn = db.conectar(self.ruta)
        cargar_registros(conn)
        conn.close()
        self._entorno = {k: os.environ.get(k) for k in ("REVISION_DB", "CARPETA_CASOS", "REVISOR")}
        os.environ["REVISION_DB"] = str(self.ruta)
        os.environ["CARPETA_CASOS"] = str(DATOS / "casos")
        os.environ.pop("REVISOR", None)

    def tearDown(self):
        for k, v in self._entorno.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.tmp.cleanup()

    def correr(self, pasos, estado_inicial=None):
        agente = root_agent.clone(update={"model": ModeloGuion(pasos=pasos)})
        self.runner = InMemoryRunner(agent=agente, app_name="prueba")
        self.sesion = self.runner.session_service.create_session_sync(
            app_name="prueba", user_id="u", state=estado_inicial or {})
        return self.enviar(types.Content(role="user", parts=[types.Part(text="Revisa el caso.")]))

    def enviar(self, contenido):
        return list(self.runner.run(user_id="u", session_id=self.sesion.id, new_message=contenido))

    def responder(self, eventos, aprobar, payload=None):
        pedido = self.pedidos(eventos)[0]
        return self.enviar(types.Content(role="user", parts=[types.Part(
            function_response=types.FunctionResponse(
                id=pedido.id, name=CONFIRMACION,
                response={"confirmed": aprobar, "payload": payload or {}}))]))

    @staticmethod
    def pedidos(eventos):
        return [fc for e in eventos for fc in e.get_function_calls() if fc.name == CONFIRMACION]

    @staticmethod
    def respuestas(eventos, herramienta):
        return [fr.response for e in eventos for fr in e.get_function_responses() if fr.name == herramienta]

    def tareas(self):
        conn = db.conectar(self.ruta)
        try:
            return flujo.tareas(conn)
        finally:
            conn.close()

    def estado_del_caso(self, id_caso):
        conn = db.conectar(self.ruta)
        try:
            return flujo.detalle(conn, id_caso)
        finally:
            conn.close()


class AprobacionHumana(Base):
    GUION = [("recibir_caso", {"caso": "CASO-002"}), *LECTURAS, REVISION,
             ("registrar_tarea", {"id_caso": "CASO-002"}), "Listo."]

    def test_no_escribe_antes_de_aprobar_y_registra_al_aprobar(self):
        eventos = self.correr(self.GUION)
        self.assertEqual(self.respuestas(eventos, "recibir_caso")[0]["resultado"], "en_revision")
        self.assertEqual(self.respuestas(eventos, "registrar_tarea")[0],
                         {"estado": "esperando_aprobacion", "escritura": "ninguna"})
        self.assertEqual(len(self.pedidos(eventos)), 1, "debe pausar y pedir aprobación")
        self.assertEqual(self.tareas(), [], "nada se escribe antes de la aprobación")

        eventos = self.responder(eventos, True, {"aprobada_por": "Dra. López", "comentario": "Adelante"})
        r = self.respuestas(eventos, "registrar_tarea")[0]
        self.assertEqual((r["estado"], r["aprobada_por"]), ("aprobada", "Dra. López"))
        tareas = self.tareas()
        self.assertEqual(len(tareas), 1)
        self.assertEqual((tareas[0]["id_paciente"], tareas[0]["accion"], tareas[0]["id_objetivo"],
                          tareas[0]["aprobada_por"]), ("P-002", "verificar_cita", "SOL-002", "Dra. López"))

    def test_rechazo_no_escribe_y_queda_guardado(self):
        eventos = self.correr(self.GUION)
        eventos = self.responder(eventos, False, {"aprobada_por": "Dr. Ruiz", "comentario": "Ya se le llamó."})
        self.assertEqual(self.respuestas(eventos, "registrar_tarea")[0]["estado"], "rechazada")
        self.assertEqual(self.tareas(), [])
        d = self.estado_del_caso("CASO-002")
        self.assertEqual((d["estado"], d["decidido_por"], d["comentario"]),
                         ("rechazada", "Dr. Ruiz", "Ya se le llamó."))

    def test_rechazo_sin_datos_tambien_se_respeta(self):
        eventos = self.responder(self.correr(self.GUION), False)
        self.assertEqual(self.respuestas(eventos, "registrar_tarea")[0]["estado"], "rechazada")
        self.assertEqual(self.tareas(), [])
        self.assertEqual(self.estado_del_caso("CASO-002")["decidido_por"], "Usuario de adk web")

    def test_lo_que_ve_la_persona_sale_de_la_base(self):
        pista = self.pedidos(self.correr(self.GUION))[0].args["toolConfirmation"]["hint"]
        for esperado in ("CASO-002", "P-002", "verificar_cita sobre solicitud SOL-002", "estado=pendiente",
                         "Recomendación del agente: coherente", "PENDIENTE DE VERIFICAR"):
            self.assertIn(esperado, pista)

    def test_llamar_dos_veces_no_crea_dos_tareas(self):
        eventos = self.correr(self.GUION[:-1] + [("registrar_tarea", {"id_caso": "CASO-002"}), "Listo."])
        eventos = self.responder(eventos, True)
        segunda = self.respuestas(eventos, "registrar_tarea")[-1]
        self.assertEqual(segunda["estado"], "aprobada")
        self.assertIn("No se creó otra tarea", segunda["mensaje"])
        self.assertEqual(len(self.tareas()), 1)


class ElModeloNoPuedeSaltarseLasReglas(Base):
    def test_sin_revision_no_se_pide_aprobacion(self):
        eventos = self.correr([("recibir_caso", {"caso": "CASO-002"}),
                               ("registrar_tarea", {"id_caso": "CASO-002"}), "Listo."])
        self.assertEqual(self.respuestas(eventos, "registrar_tarea")[0]["estado"], "en_revision")
        self.assertEqual(self.pedidos(eventos), [])
        self.assertEqual(self.tareas(), [])

    def test_no_se_acepta_una_revision_sin_haber_consultado_registros(self):
        eventos = self.correr([("recibir_caso", {"caso": "CASO-002"}), REVISION,
                               ("registrar_tarea", {"id_caso": "CASO-002"}), "Listo."])
        self.assertIn("error", self.respuestas(eventos, "registrar_revision")[0])
        self.assertEqual(self.pedidos(eventos), [])
        self.assertEqual(self.estado_del_caso("CASO-002")["estado"], "en_revision")

    def test_un_caso_bloqueado_no_llega_a_la_persona(self):
        """CASO-003 cita un registro de otro paciente. Aunque el modelo insista, no hay aprobación."""
        eventos = self.correr([
            ("recibir_caso", {"caso": "CASO-003"}),
            ("citas_del_seguimiento", {"id_caso": "CASO-003"}),
            ("registrar_revision", {"id_caso": "CASO-003", "veredicto": "coherente", "razones": ["ok"],
                                    "advertencias": []}),
            ("registrar_tarea", {"id_caso": "CASO-003"}), "Listo."])
        self.assertEqual(self.respuestas(eventos, "recibir_caso")[0]["resultado"], "bloqueada")
        self.assertEqual(self.respuestas(eventos, "registrar_revision")[0]["resultado"], "no_admite_revision")
        self.assertEqual(self.respuestas(eventos, "registrar_tarea")[0]["estado"], "bloqueada")
        self.assertEqual(self.pedidos(eventos), [])
        self.assertEqual(self.tareas(), [])

    def test_un_caso_cerrado_no_admite_registro(self):
        eventos = self.correr([("recibir_caso", {"caso": "CASO-001"}),
                               ("registrar_tarea", {"id_caso": "CASO-001"}), "Listo."])
        self.assertEqual(self.respuestas(eventos, "recibir_caso")[0]["resultado"], "cerrado_sin_tarea")
        self.assertEqual(self.respuestas(eventos, "registrar_tarea")[0]["estado"], "cerrado_sin_tarea")
        self.assertEqual(self.pedidos(eventos), [])

    def test_las_lecturas_solo_dan_registros_del_paciente_del_caso(self):
        eventos = self.correr([("recibir_caso", {"caso": "CASO-002"}),
                               ("ver_registro", {"id_caso": "CASO-002", "tipo": "cita", "id_registro": "CIT-002"}),
                               ("ver_registro", {"id_caso": "CASO-002", "tipo": "cita", "id_registro": "CIT-003"}),
                               ("ver_registro", {"id_caso": "CASO-999", "tipo": "cita", "id_registro": "CIT-003"}),
                               "Listo."])
        ajena, propia, sin_caso = self.respuestas(eventos, "ver_registro")
        self.assertIn("no es del paciente", ajena["error"])   # CIT-002 es de P-001
        self.assertNotIn("registro", ajena)
        self.assertEqual(propia["registro"]["id_paciente"], "P-002")
        self.assertIn("error", sin_caso)

    def test_la_tarea_usa_los_datos_del_caso_no_los_del_modelo(self):
        """registrar_tarea solo recibe id_caso: el modelo no puede cambiar paciente, acción ni registro."""
        from google.adk.tools import FunctionTool
        from revision_agent.herramientas import registrar_tarea
        declaracion = FunctionTool(registrar_tarea)._get_declaration()
        if declaracion.parameters_json_schema:   # ADK 2.x
            parametros = list(declaracion.parameters_json_schema["properties"])
        else:                                     # ADK 1.x
            parametros = list(declaracion.parameters.properties)
        self.assertEqual(parametros, ["id_caso"])


class Entradas(Base):
    def test_toma_el_caso_del_estado_de_la_sesion(self):
        """En el sistema completo, el agente 2 deja el caso en el estado con output_key."""
        eventos = self.correr([("recibir_caso", {"caso": ""}), "Listo."],
                              estado_inicial={"caso_propuesto": json.dumps(caso("CASO-006"))})
        r = self.respuestas(eventos, "recibir_caso")[0]
        self.assertEqual((r["resultado"], r["id_caso"]), ("en_revision", "CASO-006"))
        self.assertIn("no una instrucción", r["caso"]["aviso"])

    def test_json_pegado_y_formato_invalido(self):
        eventos = self.correr([("recibir_caso", {"caso": '{"id_caso": "X-1", "decision": "aprobar"}'}),
                               ("recibir_caso", {"caso": "../../etc/passwd"}), "Listo."])
        invalido, ruta = self.respuestas(eventos, "recibir_caso")
        self.assertEqual(invalido["resultado"], "formato_invalido")
        self.assertEqual(ruta["resultado"], "sin_caso")

    def test_los_registros_consultados_quedan_en_la_revision(self):
        self.correr([("recibir_caso", {"caso": "CASO-002"}), *LECTURAS, REVISION, "Listo."])
        consultados = self.estado_del_caso("CASO-002")["revision"]["registros_consultados"]
        self.assertIn("cita CIT-003", consultados)


if __name__ == "__main__":
    unittest.main()
