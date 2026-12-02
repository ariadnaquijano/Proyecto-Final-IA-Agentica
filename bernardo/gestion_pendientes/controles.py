"""Controles de entrada, recuperación y salida del agente de Google ADK."""

import json
import re

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from .validacion import IDENTIFICADORES, cargar_json, validar, validar_reporte, validar_integrada


def _contenido(objeto):
    return types.Content(role="model", parts=[types.Part(text=json.dumps(objeto, ensure_ascii=False))])


def _texto(contenido):
    return "".join(p.text for p in (contenido.parts or []) if p.text and not p.thought)


def _leer_propuesta(texto):
    """Acepta JSON puro o un único bloque JSON completo, nunca extrae de prosa."""
    limpio = texto.strip()
    formato = "json"
    if limpio.startswith("```"):
        bloque = re.fullmatch(r"```(?:json)?[ \t]*\r?\n(.*?)\r?\n```", limpio, re.IGNORECASE | re.DOTALL)
        if bloque is None:
            raise ValueError("Se esperaba un único bloque JSON completo, sin texto adicional")
        limpio = bloque.group(1)
        formato = "bloque_json"
    try:
        propuesta = cargar_json(limpio)
    except json.JSONDecodeError as exc:
        raise ValueError(f"La respuesta del modelo no es JSON válido (línea {exc.lineno}, columna {exc.colno})") from exc
    return propuesta, formato


def _normalizar_contenido(respuesta, propuesta):
    # Conserva metadatos, uso de tokens y firmas del proveedor en las partes.
    partes = []
    reemplazado = False
    for parte in respuesta.content.parts or []:
        if parte.text is not None and not parte.thought:
            if not reemplazado:
                partes.append(parte.model_copy(update={"text": json.dumps(propuesta, ensure_ascii=False)}))
                reemplazado = True
        else:
            partes.append(parte)
    return respuesta.model_copy(update={"content": respuesta.content.model_copy(update={"parts": partes})})


def preparar_reporte(callback_context: CallbackContext):
    # Se reinicia en cada turno, incluso si el siguiente reporte no es válido.
    callback_context.state["temp:reporte"] = None
    callback_context.state["temp:consulta_realizada"] = False
    callback_context.state["temp:referencias"] = []
    callback_context.state["temp:consultas"] = []
    callback_context.state["temp:validacion_salida"] = "pendiente"
    callback_context.state["temp:motivo_control"] = None
    callback_context.state["temp:formato_respuesta"] = None
    try:
        contenido = callback_context.user_content
        if contenido is None:
            raise ValueError("Falta el reporte JSON")
        reporte = cargar_json(_texto(contenido))
        validar_reporte(reporte)
    except ValueError as exc:
        return _contenido({"error": "reporte_invalido", "motivo": str(exc)})
    callback_context.state["temp:reporte"] = reporte
    return None


def registrar_busqueda(tool, args, tool_context, tool_response):
    if tool.name == "buscar_procedimiento" and "coincidencias" in tool_response:
        recuperadas = set(tool_context.state.get("temp:referencias", []))
        recuperadas.update(f["id"] for f in tool_response["coincidencias"])
        tool_context.state["temp:referencias"] = sorted(recuperadas)
        tool_context.state["temp:consulta_realizada"] = True
        consultas = list(tool_context.state.get("temp:consultas", []))
        consultas.append({
            "pregunta": args.get("pregunta", ""),
            "referencias": [f["id"] for f in tool_response["coincidencias"]],
            "fuente": tool_response.get("fuente", {}),
            # "hibrida" (términos y embeddings) o "terminos" con el motivo, si falló el índice.
            "busqueda": tool_response.get("busqueda", {}),
        })
        tool_context.state["temp:consultas"] = consultas
    return None


def comprobar_respuesta(callback_context: CallbackContext, llm_response: LlmResponse):
    # ADK también invoca este callback para llamadas de herramientas y fragmentos SSE.
    if llm_response.partial:
        return None
    contenido = llm_response.content
    if contenido and any(p.function_call for p in (contenido.parts or [])):
        return None
    reporte = callback_context.state["temp:reporte"]
    texto = _texto(contenido) if contenido else ""
    callback_context.state["temp:formato_respuesta"] = (
        "vacia" if not texto.strip() else "bloque_markdown" if texto.strip().startswith("```") else "texto"
    )
    try:
        if not texto.strip():
            fin = getattr(llm_response.finish_reason, "value", None)
            raise ValueError("Respuesta final del modelo sin texto visible" + (f"; finalización: {fin}" if fin else ""))
        propuesta, formato = _leer_propuesta(texto)
        callback_context.state["temp:formato_respuesta"] = formato
        validador = validar_integrada if callback_context.state.get("contrato_estructurado") else validar
        validador(reporte, propuesta)
        if not callback_context.state.get("temp:consulta_realizada"):
            raise ValueError("No se consultó el manual en este turno")
        if not set(propuesta["referencias"]).issubset(callback_context.state["temp:referencias"]):
            raise ValueError("La propuesta cita fragmentos no recuperados en este turno")
    except ValueError as exc:
        callback_context.state["temp:validacion_salida"] = "rechazada"
        callback_context.state["temp:motivo_control"] = str(exc)
        propuesta = {campo: reporte[campo] for campo in IDENTIFICADORES}
        propuesta.update(
            decision="revision_humana",
            accion_propuesta=None,
            motivo="La respuesta del modelo no superó la validación de formato o trazabilidad; requiere revisión humana.",
            evidencia=[],
            referencias=[],
        )
        if callback_context.state.get("contrato_estructurado"):
            propuesta.update(accion=None, registro_objetivo=None, area_destino=None)
        return LlmResponse(content=_contenido(propuesta))
    callback_context.state["temp:validacion_salida"] = "aceptada"
    if formato == "bloque_json":
        return _normalizar_contenido(llm_response, propuesta)
    return None
