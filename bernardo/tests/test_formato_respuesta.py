import json
from types import SimpleNamespace
import unittest

from google.adk.models.llm_response import LlmResponse
from google.genai import types

from gestion_pendientes.controles import comprobar_respuesta
from gestion_pendientes.evaluacion import cargar_casos
from gestion_pendientes.servicio import procesar_reporte
from tests.test_agente import ModeloSimulado, consulta, respuesta


class FormatoRespuestaTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.caso = cargar_casos()[0]
        self.json = json.dumps(self.caso["respuesta_referencia"], ensure_ascii=False)

    async def ejecutar(self, texto):
        modelo = ModeloSimulado(respuestas=[consulta(self.caso["consulta_prueba"]), respuesta(texto)])
        return await procesar_reporte(self.caso["reporte"], modelo=modelo)

    async def test_bloque_completo_se_normaliza_antes_de_integracion(self):
        for texto in (f"```json\n{self.json}\n```", f"```\n{self.json}\n```",
                      f" \n```JSON\r\n{self.json}\r\n```\n "):
            with self.subTest(texto=texto[:12]):
                resultado = await self.ejecutar(texto)
                self.assertEqual(resultado["estado"], "ok")
                self.assertEqual(resultado["propuesta"], self.caso["respuesta_referencia"])
                self.assertEqual(resultado["auditoria"]["formato_respuesta"], "bloque_json")

    async def test_json_puro_permanece_valido(self):
        resultado = await self.ejecutar(self.json)
        self.assertEqual(resultado["estado"], "ok")
        self.assertEqual(resultado["auditoria"]["formato_respuesta"], "json")

    async def test_no_extrae_json_de_prosa_ni_de_varios_bloques(self):
        bloque = f"```json\n{self.json}\n```"
        for texto in (f"Aquí está: {bloque}", f"{bloque}\nExplicación adicional.",
                      f"{bloque}\n{bloque}", f"```python\n{self.json}\n```",
                      self.json + self.json):
            with self.subTest(texto=texto[:15]):
                self.assertEqual((await self.ejecutar(texto))["estado"], "revision_tecnica")

    async def test_normalizar_no_omite_validacion(self):
        propuesta = self.caso["respuesta_referencia"]
        for invalida in ({}, dict(propuesta, id_paciente="OTRO"),
                         dict(propuesta, referencias=["P3-A3"]), dict(propuesta, evidencia=["INVENTADA"])):
            with self.subTest(invalida=invalida):
                resultado = await self.ejecutar(f"```json\n{json.dumps(invalida)}\n```")
                self.assertEqual(resultado["estado"], "revision_tecnica")

    async def test_claves_duplicadas_en_bloque_siguen_rechazadas(self):
        texto = self.json[:-1] + ', "decision": "revision_humana"}'
        resultado = await self.ejecutar(f"```json\n{texto}\n```")
        self.assertEqual(resultado["estado"], "revision_tecnica")
        self.assertIn("duplicados", resultado["error"]["mensaje"])

    async def test_diagnostico_distingue_vacio_de_texto_invalido(self):
        vacio = await self.ejecutar(" ")
        texto = await self.ejecutar("Respuesta no estructurada")
        self.assertEqual(vacio["auditoria"]["formato_respuesta"], "vacia")
        self.assertIn("sin texto visible", vacio["error"]["mensaje"])
        self.assertEqual(texto["auditoria"]["formato_respuesta"], "texto")
        self.assertIn("no es JSON válido", texto["error"]["mensaje"])

    def test_normalizacion_conserva_firma_y_metadatos(self):
        contexto = SimpleNamespace(state={
            "temp:reporte": self.caso["reporte"], "temp:consulta_realizada": True,
            "temp:referencias": ["P3-A4"],
        })
        original = LlmResponse(
            content=types.Content(role="model", parts=[
                types.Part(text="Razonamiento", thought=True),
                types.Part(text=f"```json\n{self.json}\n```", thought_signature=b"firma-prueba"),
            ]),
            finish_reason=types.FinishReason.STOP,
            usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=5),
        )
        nueva = comprobar_respuesta(contexto, original)
        self.assertEqual(nueva.content.parts[1].thought_signature, b"firma-prueba")
        self.assertTrue(nueva.content.parts[0].thought)
        self.assertEqual(nueva.finish_reason, original.finish_reason)
        self.assertEqual(nueva.usage_metadata, original.usage_metadata)
        self.assertEqual(json.loads(nueva.content.parts[1].text), self.caso["respuesta_referencia"])
        self.assertTrue(original.content.parts[1].text.startswith("```"))
