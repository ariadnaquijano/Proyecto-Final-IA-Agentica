"""Un flujo fijo en lugar del modelo: sigue siempre los mismos pasos y siempre opina "coherente".

Es la línea base de `python evaluar_agente.py --linea-base`. No razona, así que falla justo en los
casos que requieren criterio. Sirve para mostrar qué aporta el agente y para probar la evaluación
sin gastar cuota.
"""

import re
from typing import AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types


class ModeloIngenuo(BaseLlm):
    model: str = "ingenuo"

    async def generate_content_async(self, llm_request: LlmRequest, stream: bool = False
                                     ) -> AsyncGenerator[LlmResponse, None]:
        id_caso, hechas, ultima = "", [], {}
        for contenido in llm_request.contents:
            for parte in contenido.parts or []:
                if parte.text and (m := re.search(r"Revisa el caso (\S+)", parte.text)):
                    id_caso = m.group(1)
                if parte.function_response and parte.function_response.name != "adk_request_confirmation":
                    hechas.append(parte.function_response.name)
                    ultima = parte.function_response.response or {}

        def llamar(nombre, **args):
            return types.Part(function_call=types.FunctionCall(name=nombre, args=args))

        if not hechas:
            parte = llamar("recibir_caso", caso=id_caso)
        elif hechas[-1] == "recibir_caso" and ultima.get("resultado") == "en_revision":
            parte = llamar("citas_del_seguimiento", id_caso=id_caso)
        elif hechas[-1] == "citas_del_seguimiento":
            parte = llamar("tareas_abiertas_del_paciente", id_caso=id_caso)
        elif hechas[-1] == "tareas_abiertas_del_paciente":
            parte = llamar("registrar_revision", id_caso=id_caso, veredicto="coherente",
                           razones=["Los registros citados existen."], advertencias=[])
        elif hechas[-1] == "registrar_revision":
            parte = llamar("registrar_tarea", id_caso=id_caso)
        else:
            parte = types.Part(text="Terminé.")
        yield LlmResponse(content=types.Content(role="model", parts=[parte]))
