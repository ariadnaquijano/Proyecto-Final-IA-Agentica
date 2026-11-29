from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import Field

from agente_seguimiento.integracion import investigar_y_entregar_a_bernardo


RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ / "bernardo") not in sys.path:
    sys.path.insert(0, str(RAIZ / "bernardo"))

from gestion_pendientes.validacion import validar_reporte


class ModeloAriadnaIntegracion(BaseLlm):
    model: str = "simulacion_ariadna"
    llamada: int = 0

    async def generate_content_async(self, llm_request, stream=False):
        pasos = ["consultar_contexto", "consultar_citas", "consultar_solicitudes"]
        if self.llamada < len(pasos):
            parte = types.Part(function_call=types.FunctionCall(name=pasos[self.llamada], args={}))
        else:
            reporte = {
                "id_caso": "CASO-C05",
                "id_paciente": "P-0004",
                "id_seguimiento": "SEG-0004",
                "conclusion": "reprogramacion",
                "evidencia": [
                    {"id": "CIT-09531", "detalle": "cancelada"},
                    {"id": "SOL-2955", "detalle": "pendiente"},
                ],
                "datos_faltantes": [],
            }
            parte = types.Part(text=json.dumps(reporte, ensure_ascii=False))
        self.llamada += 1
        yield LlmResponse(content=types.Content(role="model", parts=[parte]))


class ModeloBernardoIntegracion(BaseLlm):
    model: str = "simulacion_bernardo"
    llamada: int = 0
    propuesta: dict = Field(default_factory=lambda: {
        "id_caso": "CASO-C05",
        "id_paciente": "P-0004",
        "id_seguimiento": "SEG-0004",
        "decision": "proponer_tarea",
        "accion_propuesta": "Verificar el estado de la solicitud de reprogramacion",
        "motivo": "La solicitud continua pendiente y no tiene una cita asignada.",
        "evidencia": ["CIT-09531", "SOL-2955"],
        "referencias": ["P3-A3"],
    })

    async def generate_content_async(self, llm_request, stream=False):
        if self.llamada == 0:
            parte = types.Part(function_call=types.FunctionCall(
                name="buscar_procedimiento", args={"pregunta": "disponibilidad solicitud pendiente"}
            ))
        else:
            parte = types.Part(text=json.dumps(self.propuesta, ensure_ascii=False))
        self.llamada += 1
        yield LlmResponse(content=types.Content(role="model", parts=[parte]))


class IntegracionBernardoTests(unittest.IsolatedAsyncioTestCase):
    async def test_reporte_realmente_llega_a_procesar_reporte(self):
        caso = {"id_caso": "CASO-C05", "id_paciente": "P-0004", "id_seguimiento": "SEG-0004"}
        resultado = await investigar_y_entregar_a_bernardo(
            caso,
            modelo_ariadna=ModeloAriadnaIntegracion(),
            modelo_bernardo=ModeloBernardoIntegracion(),
        )
        self.assertEqual(resultado["ariadna"]["estado"], "ok", resultado)
        validar_reporte(resultado["ariadna"]["reporte"])
        self.assertEqual(resultado["bernardo"]["estado"], "ok", resultado)
        self.assertEqual(resultado["bernardo"]["propuesta"]["id_caso"], "CASO-C05")
        self.assertEqual(resultado["bernardo"]["propuesta"]["evidencia"], ["CIT-09531", "SOL-2955"])


if __name__ == "__main__":
    unittest.main()
