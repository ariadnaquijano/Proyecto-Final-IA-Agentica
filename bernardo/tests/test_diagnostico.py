import json
import os
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from google.genai import errors, types

from diagnosticar_gemini import diagnosticar, probar_api
from gestion_pendientes.errores import describir_error


class ErroresTests(unittest.TestCase):
    def test_conserva_http_sin_publicar_mensaje_ni_detalles(self):
        error = errors.ServerError(503, {"error": {
            "code": 503, "status": "UNAVAILABLE", "message": "SECRETO_NO_PUBLICAR",
            "details": [{"url": "https://ejemplo/?key=CLAVE_PRIVADA"}],
        }})
        resultado = describir_error(error)
        self.assertEqual(resultado["http_status"], 503)
        self.assertEqual(resultado["estado_api"], "UNAVAILABLE")
        self.assertNotIn("SECRETO", json.dumps(resultado))
        self.assertNotIn("CLAVE_PRIVADA", json.dumps(resultado))

    def test_estado_api_desconocido_no_se_publica(self):
        error = errors.ClientError(400, {"error": {"status": "SECRETO", "message": "SECRETO"}})
        resultado = describir_error(error)
        self.assertNotIn("estado_api", resultado)
        self.assertNotIn("SECRETO", json.dumps(resultado))

    def test_detecta_dns_en_causa(self):
        error = RuntimeError("Mensaje privado")
        error.__cause__ = socket.gaierror("Host privado")
        resultado = describir_error(error)
        self.assertEqual(resultado["codigo"], "error_dns")
        self.assertNotIn("privado", json.dumps(resultado))


class DiagnosticoTests(unittest.IsolatedAsyncioTestCase):
    def cliente(self):
        respuesta = types.GenerateContentResponse(candidates=[types.Candidate(
            content=types.Content(parts=[types.Part(text="OK")]), finish_reason="STOP",
        )])
        return SimpleNamespace(models=SimpleNamespace(
            get=AsyncMock(return_value=types.Model(name="models/prueba")),
            generate_content=AsyncMock(return_value=respuesta),
        ))

    async def test_consulta_y_generacion_sin_datos_de_pacientes(self):
        cliente = self.cliente()
        etapas = await probar_api(cliente, "prueba")
        self.assertEqual([e["estado"] for e in etapas], ["ok", "ok"])
        self.assertTrue(etapas[1]["respuesta_es_ok"])
        cliente.models.get.assert_awaited_once_with(model="prueba")
        argumentos = cliente.models.generate_content.call_args.kwargs
        self.assertEqual(argumentos["contents"], "Responde solamente con la palabra OK.")
        self.assertIsNone(argumentos["config"].tools)

    async def test_fallo_en_consulta_no_genera_texto(self):
        cliente = self.cliente()
        cliente.models.get.side_effect = errors.ClientError(403, {"error": {"status": "PERMISSION_DENIED"}})
        etapas = await probar_api(cliente, "prueba")
        self.assertEqual(len(etapas), 1)
        self.assertEqual(etapas[0]["error"]["http_status"], 403)
        cliente.models.generate_content.assert_not_awaited()

    async def test_modelo_accesible_pero_generacion_falla(self):
        cliente = self.cliente()
        cliente.models.generate_content.side_effect = errors.ServerError(500, {"error": {"status": "INTERNAL"}})
        etapas = await probar_api(cliente, "prueba")
        self.assertEqual(etapas[0]["estado"], "ok")
        self.assertEqual(etapas[1]["error"]["http_status"], 500)

    async def test_respuesta_sin_texto_no_se_marca_exitosa(self):
        cliente = self.cliente()
        cliente.models.generate_content.return_value = types.GenerateContentResponse(
            candidates=[types.Candidate(finish_reason="MAX_TOKENS")])
        etapas = await probar_api(cliente, "prueba")
        self.assertEqual(etapas[1]["estado"], "sin_texto")
        self.assertEqual(etapas[1]["finalizaciones"], ["MAX_TOKENS"])

    async def test_sin_clave_o_vertex_no_intenta_cliente(self):
        for entorno, codigo in (({}, "sin_clave"), ({"GOOGLE_GENAI_USE_VERTEXAI": "true"}, "backend_no_admitido")):
            with self.subTest(codigo=codigo), patch.dict(os.environ, entorno, clear=True), patch("diagnosticar_gemini.genai.Client") as cliente:
                resultado = await diagnosticar(modelo="prueba")
                self.assertEqual(resultado["error"]["codigo"], codigo)
                cliente.assert_not_called()
