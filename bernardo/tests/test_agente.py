import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import Field

from gestion_pendientes.agent import root_agent
from gestion_pendientes.validacion import validar
from probar import leer

RAIZ = Path(__file__).resolve().parents[1]


def respuesta(objeto):
    texto = objeto if isinstance(objeto, str) else json.dumps(objeto, ensure_ascii=False)
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=texto)]))


def consulta(pregunta):
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(
        function_call=types.FunctionCall(name="buscar_procedimiento", args={"pregunta": pregunta}),
    )]))


class ModeloSimulado(BaseLlm):
    model: str = "simulado"
    respuestas: list[LlmResponse] = Field(default_factory=list)
    llamadas: int = 0
    recibio_resultado: bool = False

    async def generate_content_async(self, llm_request, stream=False):
        self.llamadas += 1
        self.recibio_resultado |= any(
            p.function_response is not None
            for contenido in llm_request.contents for p in (contenido.parts or [])
        )
        if not self.respuestas:
            raise AssertionError("El agente pidió una respuesta no prevista")
        yield self.respuestas.pop(0)


class AgenteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.modelo = ModeloSimulado()
        agente = root_agent.model_copy(deep=True, update={"model": self.modelo})
        servicio = InMemorySessionService()
        self.runner = Runner(agent=agente, app_name="pruebas", session_service=servicio)
        self.sesion = await servicio.create_session(app_name="pruebas", user_id="pruebas")

    async def asyncTearDown(self):
        await self.runner.close()

    async def ejecutar(self, reporte):
        texto = reporte if isinstance(reporte, str) else json.dumps(reporte)
        contenido = types.Content(role="user", parts=[types.Part(text=texto)])
        finales = []
        async for evento in self.runner.run_async(user_id="pruebas", session_id=self.sesion.id, new_message=contenido):
            if evento.is_final_response() and evento.content:
                finales.append(json.loads("".join(p.text for p in evento.content.parts if p.text and not p.thought)))
        self.assertEqual(len(finales), 1)
        return finales[0]

    async def test_tres_casos_con_herramienta_real(self):
        for numero, pregunta in (("01", "confirmada"), ("02", "disponibilidad"), ("03", "xyzabc")):
            with self.subTest(caso=numero):
                reporte = leer(RAIZ / "ejemplos" / f"{numero}_ari.json")
                propuesta = leer(RAIZ / "ejemplos" / f"{numero}_esperado.json")
                self.modelo.respuestas.extend([consulta(pregunta), respuesta(propuesta)])
                salida = await self.ejecutar(reporte)
                self.assertEqual(salida, propuesta)
                validar(reporte, salida)
        self.assertTrue(self.modelo.recibio_resultado)
        self.assertEqual(self.modelo.llamadas, 6)

    async def test_entrada_invalida_no_llama_modelo(self):
        for entrada in ("hola", "[]", "{}", '{"id":1,"id":2}'):
            with self.subTest(entrada=entrada):
                salida = await self.ejecutar(entrada)
                self.assertEqual(salida["error"], "reporte_invalido")
        self.assertEqual(self.modelo.llamadas, 0)

    async def test_salida_invalida_se_deriva_a_revision(self):
        reporte = leer(RAIZ / "ejemplos/02_ari.json")
        propuesta = leer(RAIZ / "ejemplos/02_esperado.json")
        for salida in ("no es JSON", {}, dict(propuesta, id_paciente="OTRO"), dict(propuesta, evidencia=[{}])):
            with self.subTest(salida=salida):
                self.modelo.respuestas.extend([consulta("disponibilidad"), respuesta(salida)])
                resultado = await self.ejecutar(reporte)
                self.assertEqual(resultado["decision"], "revision_humana")
                validar(reporte, resultado)

    async def test_no_acepta_respuesta_sin_consultar_manual(self):
        reporte = leer(RAIZ / "ejemplos/02_ari.json")
        self.modelo.respuestas.append(respuesta(leer(RAIZ / "ejemplos/02_esperado.json")))
        self.assertEqual((await self.ejecutar(reporte))["decision"], "revision_humana")

    async def test_referencia_existente_pero_no_recuperada(self):
        reporte = leer(RAIZ / "ejemplos/02_ari.json")
        self.modelo.respuestas.extend([consulta("confirmada"), respuesta(leer(RAIZ / "ejemplos/02_esperado.json"))])
        self.assertEqual((await self.ejecutar(reporte))["decision"], "revision_humana")

    async def test_no_reutiliza_busqueda_del_turno_anterior(self):
        reporte = leer(RAIZ / "ejemplos/02_ari.json")
        propuesta = leer(RAIZ / "ejemplos/02_esperado.json")
        self.modelo.respuestas.extend([consulta("disponibilidad"), respuesta(propuesta), respuesta(propuesta)])
        self.assertEqual((await self.ejecutar(reporte))["decision"], "proponer_tarea")
        self.assertEqual((await self.ejecutar(reporte))["decision"], "revision_humana")

    async def test_acumula_referencias_de_varias_busquedas(self):
        reporte = leer(RAIZ / "ejemplos/02_ari.json")
        propuesta = leer(RAIZ / "ejemplos/02_esperado.json")
        self.modelo.respuestas.extend([
            consulta("disponibilidad"), consulta("confirmada"), respuesta(propuesta),
        ])
        self.assertEqual(await self.ejecutar(reporte), propuesta)

    async def test_respuesta_vacia_se_deriva_a_revision(self):
        reporte = leer(RAIZ / "ejemplos/02_ari.json")
        self.modelo.respuestas.append(LlmResponse())
        resultado = await self.ejecutar(reporte)
        self.assertEqual(resultado["decision"], "revision_humana")
        validar(reporte, resultado)

    async def test_reportes_sucesivos_no_mezclan_identificadores(self):
        primero = leer(RAIZ / "ejemplos/01_ari.json")
        segundo = leer(RAIZ / "ejemplos/02_ari.json")
        propuesta = leer(RAIZ / "ejemplos/01_esperado.json")
        self.modelo.respuestas.extend([
            consulta("confirmada"), respuesta(propuesta),
            consulta("confirmada"), respuesta(propuesta),
        ])
        self.assertEqual(await self.ejecutar(primero), propuesta)
        resultado = await self.ejecutar(segundo)
        self.assertEqual(resultado["decision"], "revision_humana")
        validar(segundo, resultado)


class ConfiguracionTests(unittest.TestCase):
    def test_modelo_vacio_y_espacios(self):
        for valor, esperado in (("", "gemini-3.5-flash-lite"), ("   ", "gemini-3.5-flash-lite"), (" modelo-prueba ", "modelo-prueba")):
            with self.subTest(valor=valor):
                resultado = subprocess.run(
                    [sys.executable, "-c", "from gestion_pendientes.agent import root_agent; print(root_agent.model.model)"],
                    cwd=RAIZ, env=dict(os.environ, MODELO_GEMINI=valor),
                    capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(resultado.returncode, 0, resultado.stderr)
                self.assertEqual(resultado.stdout.strip(), esperado)
