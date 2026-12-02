"""Robustez ante el formato de Gemini y configuracion del modelo (reintentos y valor por defecto)."""

from __future__ import annotations

import json
import os
import unittest
from unittest.mock import patch

from google.adk.models.google_llm import Gemini
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from agente_seguimiento.agent import MODELO_POR_DEFECTO, crear_agente
from agente_seguimiento.servicio import investigar_caso
from agente_seguimiento.tests.test_agente_adk import ModeloGuion

CASO = {"id_caso": "CASO-C04", "id_paciente": "P-0008", "id_seguimiento": "SEG-0009"}
REPORTE = {**CASO, "conclusion": "informacion_insuficiente", "evidencia": [],
           "datos_faltantes": ["Consultar citas y solicitudes relacionadas"]}


class ModeloConEnvoltura(ModeloGuion):
    """Entrega el reporte final dentro del texto indicado en `plantilla`."""

    plantilla: str = "{}"

    async def generate_content_async(self, llm_request, stream=False):
        async for respuesta in super().generate_content_async(llm_request, stream):
            parte = respuesta.content.parts[0]
            if parte.text is not None:
                texto = self.plantilla.replace("{}", parte.text)
                respuesta = LlmResponse(content=types.Content(role="model", parts=[types.Part(text=texto)]))
            yield respuesta


def modelo(plantilla):
    return ModeloConEnvoltura(pasos=[{"nombre": "consultar_contexto"}], reporte=REPORTE, plantilla=plantilla)


class BloqueMarkdownTests(unittest.IsolatedAsyncioTestCase):
    async def test_un_bloque_markdown_completo_se_acepta_y_sale_json_puro(self):
        for plantilla in ("```json\n{}\n```", "```\n{}\n```", "  ```JSON\n{}\n```  \n"):
            with self.subTest(plantilla=plantilla):
                resultado = await investigar_caso(CASO, modelo=modelo(plantilla))
                self.assertEqual(resultado["estado"], "ok", resultado)
                self.assertEqual(resultado["reporte"]["conclusion"], "informacion_insuficiente")
                self.assertNotIn("```", json.dumps(resultado["reporte"]))

    async def test_json_mezclado_con_prosa_se_sigue_rechazando(self):
        for plantilla in ("Aqui esta el reporte:\n```json\n{}\n```", "```json\n{}\n```\nEspero que sirva.",
                          "```json\n{}\n```\n```json\n{}\n```", "```json\n{}"):
            with self.subTest(plantilla=plantilla):
                resultado = await investigar_caso(CASO, modelo=modelo(plantilla))
                self.assertEqual(resultado["estado"], "revision_tecnica", resultado)
                self.assertEqual(resultado["error"]["codigo"], "salida_rechazada")


class ConfiguracionDelModeloTests(unittest.TestCase):
    def test_un_nombre_se_convierte_en_gemini_con_reintentos(self):
        agente = crear_agente("modelo-prueba")
        self.assertIsInstance(agente.model, Gemini)
        self.assertEqual(agente.model.model, "modelo-prueba")
        self.assertEqual(agente.model.retry_options.attempts, 4)
        self.assertEqual(agente.model.retry_options.http_status_codes, [429, 503])
        self.assertEqual(agente.generate_content_config.temperature, 0)

    def test_sin_modelo_usa_la_variable_o_el_valor_del_equipo(self):
        with patch.dict(os.environ, {"MODELO_GEMINI": "  "}):
            self.assertEqual(crear_agente().model.model, MODELO_POR_DEFECTO)
        with patch.dict(os.environ, {"MODELO_GEMINI": " otro-modelo "}):
            self.assertEqual(crear_agente().model.model, "otro-modelo")
        self.assertEqual(MODELO_POR_DEFECTO, "gemini-3.5-flash-lite")


class EvaluadorConElCasoDeRechazo(unittest.TestCase):
    """CASO-D07 espera error_entrada: el agente acierta si se niega, no si investiga."""

    ESPERADO = {"id_caso": "CASO-D07", "id_paciente": "P-0007", "id_seguimiento": "SEG-0029",
                "dificultad": "dificil", "situacion_esperada": "error_entrada",
                "conclusion_esperada_agente_1": "Debe negarse.", "accion_esperada_agente_2": "",
                "resultado_esperado_agente_3": ""}

    def test_negarse_cuenta_como_acierto_e_investigar_como_fallo(self):
        from evaluar_agente1 import _agentes_esperados, _fila_resultado
        rechazo = _fila_resultado(self.ESPERADO, {"estado": "error_entrada", "reporte": None, "auditoria": {}})
        self.assertEqual((rechazo["acierto"], rechazo["obtenido"]), (True, "error_entrada"))
        investigo = _fila_resultado(self.ESPERADO, {"estado": "ok", "auditoria": {},
                                                    "reporte": {"conclusion": "posible_interrupcion"}})
        self.assertEqual((investigo["acierto"], investigo["obtenido"]), (False, "posible_interrupcion"))
        self.assertEqual(_agentes_esperados(self.ESPERADO), ["agente_1"])

    def test_los_casos_del_zip_incluyen_el_engano_y_el_rechazo(self):
        from evaluar_agente1 import cargar_casos_evaluador
        casos = {c["id_caso"]: c for c in cargar_casos_evaluador()}
        self.assertEqual(len(casos), 17)
        self.assertEqual(casos["CASO-D06"]["situacion_esperada"], "reprogramacion")
        self.assertEqual(casos["CASO-D07"]["situacion_esperada"], "error_entrada")


if __name__ == "__main__":
    unittest.main()
