"""Definicion de Google ADK y controles de entrada/salida del Agente 1."""

from __future__ import annotations

import json
import os

from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from .datos import ErrorDatos, RepositorioSeguimiento
from .herramientas import (
    CLAVE_CASO,
    CLAVE_CONSULTADOS,
    CLAVE_LLAMADAS,
    CLAVE_RUTA_DB,
    consultar_atenciones,
    consultar_citas,
    consultar_citas_del_paciente,
    consultar_contexto,
    consultar_registro,
    consultar_solicitudes,
)
from .instrucciones import INSTRUCCIONES
from .validacion import (
    cargar_json,
    reporte_conservador,
    validar_caso,
    validar_y_normalizar_reporte,
)


def _contenido_json(objeto: dict) -> types.Content:
    return types.Content(
        role="model", parts=[types.Part(text=json.dumps(objeto, ensure_ascii=False))]
    )


def _texto(contenido: types.Content | None) -> str:
    if contenido is None:
        return ""
    return "".join(
        parte.text
        for parte in (contenido.parts or [])
        if parte.text and not parte.thought
    )


def preparar_caso(callback_context: CallbackContext):
    """Valida forma y pertenencia antes de consumir una llamada de modelo."""
    callback_context.state[CLAVE_CASO] = None
    callback_context.state[CLAVE_CONSULTADOS] = {}
    callback_context.state[CLAVE_LLAMADAS] = []
    callback_context.state["temp:validacion_salida"] = "pendiente"
    callback_context.state["temp:motivo_control"] = None
    try:
        texto = _texto(callback_context.user_content)
        if not texto.strip():
            raise ValueError("Falta el caso JSON")
        caso = validar_caso(cargar_json(texto))
        repo = RepositorioSeguimiento(callback_context.state.get(CLAVE_RUTA_DB) or None)
        repo.contexto(caso["id_paciente"], caso["id_seguimiento"])
    except (ValueError, ErrorDatos, FileNotFoundError) as exc:
        callback_context.state["temp:validacion_salida"] = "error_entrada"
        callback_context.state["temp:motivo_control"] = str(exc)
        return _contenido_json({"error": "caso_invalido", "motivo": str(exc)})
    callback_context.state[CLAVE_CASO] = caso
    return None


def _reemplazar_texto(llm_response: LlmResponse, reporte: dict) -> LlmResponse:
    contenido = llm_response.content or types.Content(role="model", parts=[])
    partes = []
    reemplazado = False
    for parte in contenido.parts or []:
        if parte.text is not None and not parte.thought:
            if not reemplazado:
                partes.append(
                    parte.model_copy(update={"text": json.dumps(reporte, ensure_ascii=False)})
                )
                reemplazado = True
        else:
            partes.append(parte)
    if not reemplazado:
        partes.append(types.Part(text=json.dumps(reporte, ensure_ascii=False)))
    return llm_response.model_copy(
        update={"content": contenido.model_copy(update={"parts": partes})}
    )


def comprobar_reporte(callback_context: CallbackContext, llm_response: LlmResponse):
    """Rechaza evidencia no consultada y normaliza detalles desde SQLite."""
    if llm_response.partial:
        return None
    contenido = llm_response.content
    if contenido and any(parte.function_call for parte in (contenido.parts or [])):
        return None
    caso = callback_context.state.get(CLAVE_CASO)
    if not isinstance(caso, dict):
        return None
    try:
        texto = _texto(contenido)
        if not texto.strip():
            raise ValueError("Respuesta final sin texto JSON")
        if texto.lstrip().startswith("```"):
            raise ValueError("La respuesta debe ser JSON puro, sin bloque Markdown")
        reporte = validar_y_normalizar_reporte(
            cargar_json(texto),
            caso,
            dict(callback_context.state.get(CLAVE_CONSULTADOS) or {}),
        )
    except (ValueError, json.JSONDecodeError) as exc:
        callback_context.state["temp:validacion_salida"] = "rechazada"
        callback_context.state["temp:motivo_control"] = str(exc)
        reporte = reporte_conservador(caso, str(exc))
        return _reemplazar_texto(llm_response, reporte)
    callback_context.state["temp:validacion_salida"] = "aceptada"
    return _reemplazar_texto(llm_response, reporte)


def crear_agente(modelo=None) -> Agent:
    """Crea una instancia aislada; permite inyectar un BaseLlm en pruebas."""
    return Agent(
        name="agente_seguimiento",
        model=modelo if modelo is not None else (
            os.getenv("MODELO_GEMINI", "").strip() or "gemini-3.8-flash"
        ),
        description=(
            "Investiga registros sinteticos de seguimiento y entrega a Bernardo un reporte "
            "estructurado, trazable y de solo lectura."
        ),
        instruction=INSTRUCCIONES,
        tools=[
            consultar_contexto,
            consultar_citas,
            consultar_solicitudes,
            consultar_atenciones,
            consultar_citas_del_paciente,
            consultar_registro,
        ],
        before_agent_callback=preparar_caso,
        after_model_callback=comprobar_reporte,
        generate_content_config=types.GenerateContentConfig(temperature=0),
        output_key="reporte_seguimiento",
    )


root_agent = crear_agente()
