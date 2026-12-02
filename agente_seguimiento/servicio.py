"""Frontera programatica para ejecutar el Agente 1 con sesiones aisladas."""

from __future__ import annotations

import asyncio
from copy import deepcopy
import json
import math
from pathlib import Path
import time
from uuid import uuid4

from google.adk.agents.invocation_context import LlmCallsLimitExceededError
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from google.genai.errors import APIError

from .agent import crear_agente
from .datos import ErrorDatos, RepositorioSeguimiento, resolver_ruta_db
from .herramientas import CLAVE_CONSULTADOS, CLAVE_LLAMADAS, CLAVE_RUTA_DB
from .validacion import cargar_json, validar_caso


VERSION = "1.0"

ESTADOS_API_SEGUROS = frozenset({
    "CANCELLED",
    "UNKNOWN",
    "INVALID_ARGUMENT",
    "DEADLINE_EXCEEDED",
    "NOT_FOUND",
    "ALREADY_EXISTS",
    "PERMISSION_DENIED",
    "RESOURCE_EXHAUSTED",
    "FAILED_PRECONDITION",
    "ABORTED",
    "OUT_OF_RANGE",
    "UNIMPLEMENTED",
    "INTERNAL",
    "UNAVAILABLE",
    "DATA_LOSS",
    "UNAUTHENTICATED",
})


def _error_seguro(exc: Exception) -> dict:
    """No devuelve mensajes crudos del proveedor, que podrian contener secretos."""
    if isinstance(exc, (ValueError, ErrorDatos, FileNotFoundError)):
        return {"codigo": "error_datos", "mensaje": str(exc), "tipo": type(exc).__name__}
    error = {
        "codigo": "error_ejecucion",
        "mensaje": "No fue posible completar la ejecucion del agente.",
        "tipo": type(exc).__name__,
    }
    if isinstance(exc, APIError):
        if type(exc.code) is int and 100 <= exc.code <= 599:
            error["http_status"] = exc.code
        if isinstance(exc.status, str) and exc.status in ESTADOS_API_SEGUROS:
            error["estado_api"] = exc.status
    return error


async def investigar_caso(
    caso,
    *,
    modelo=None,
    ruta_db: str | Path | None = None,
    tiempo_limite: float = 60,
    max_llm_calls: int = 8,
) -> dict:
    """Ejecuta una investigacion y devuelve reporte, error y auditoria.

    ``modelo`` acepta un nombre Gemini o un BaseLlm, lo que permite pruebas sin red.
    La base se abre solo en modo lectura y cada llamada usa una sesion nueva.
    """
    if (
        isinstance(tiempo_limite, bool)
        or not isinstance(tiempo_limite, (int, float))
        or not math.isfinite(tiempo_limite)
        or tiempo_limite <= 0
    ):
        raise ValueError("tiempo_limite debe ser un numero positivo y finito")
    if type(max_llm_calls) is not int or max_llm_calls <= 0:
        raise ValueError("max_llm_calls debe ser un entero positivo")

    agente = crear_agente(modelo)
    modelo_agente = getattr(agente.model, "model", agente.model)
    resultado = {
        "version": VERSION,
        "id_ejecucion": str(uuid4()),
        "estado": "error_entrada",
        "reporte": None,
        "error": None,
        "auditoria": {
            "modelo": modelo_agente,
            "fecha_corte": None,
            "herramientas": [],
            "registros_consultados": [],
            "validacion_salida": "pendiente",
            "tokens_entrada": None,
            "tokens_salida": None,
            "latencia_ms": 0,
        },
    }
    try:
        entrada = cargar_json(caso) if isinstance(caso, str) else deepcopy(caso)
        entrada = validar_caso(entrada)
        db = resolver_ruta_db(ruta_db)
        repo = RepositorioSeguimiento(db)
        repo.contexto(entrada["id_paciente"], entrada["id_seguimiento"])
        resultado["auditoria"]["fecha_corte"] = repo.fecha_corte()
        mensaje = json.dumps(entrada, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError, ErrorDatos, FileNotFoundError) as exc:
        resultado["error"] = {"codigo": "caso_invalido", "mensaje": str(exc)}
        return resultado

    sesiones = InMemorySessionService()
    traza = {}

    def capturar(contexto):
        for clave in (
            CLAVE_CONSULTADOS,
            CLAVE_LLAMADAS,
            "temp:validacion_salida",
            "temp:motivo_control",
        ):
            traza[clave] = deepcopy(contexto.state.get(clave))

    control_modelo = agente.after_model_callback

    def observar_modelo(callback_context, llm_response):
        respuesta = control_modelo(callback_context, llm_response)
        capturar(callback_context)
        return respuesta

    def observar_herramienta(tool, args, tool_context, tool_response):
        capturar(tool_context)
        return None

    agente.after_model_callback = observar_modelo
    agente.after_tool_callback = observar_herramienta
    runner = Runner(agent=agente, app_name="agente_seguimiento", session_service=sesiones)
    inicio = time.perf_counter()
    tokens_entrada = 0
    tokens_salida = 0
    hay_uso = False
    try:
        sesion = await sesiones.create_session(
            app_name="agente_seguimiento",
            user_id="integracion",
            state={CLAVE_RUTA_DB: str(db)},
        )
        finales = []

        async def ejecutar():
            nonlocal tokens_entrada, tokens_salida, hay_uso
            async for evento in runner.run_async(
                user_id="integracion",
                session_id=sesion.id,
                new_message=types.Content(role="user", parts=[types.Part(text=mensaje)]),
                run_config=RunConfig(
                    max_llm_calls=max_llm_calls, streaming_mode=StreamingMode.NONE
                ),
            ):
                uso = getattr(evento, "usage_metadata", None)
                if uso:
                    hay_uso = True
                    tokens_entrada += uso.prompt_token_count or 0
                    tokens_salida += (uso.candidates_token_count or 0) + (
                        getattr(uso, "thoughts_token_count", 0) or 0
                    )
                if evento.is_final_response() and evento.content:
                    texto = "".join(
                        parte.text
                        for parte in (evento.content.parts or [])
                        if parte.text and not parte.thought
                    )
                    if texto:
                        finales.append(cargar_json(texto))

        await asyncio.wait_for(ejecutar(), timeout=tiempo_limite)
        if len(finales) != 1:
            raise ValueError("Se esperaba exactamente un reporte final")
        resultado["reporte"] = finales[0]
        validacion = traza.get("temp:validacion_salida", "pendiente")
        resultado["estado"] = "ok" if validacion == "aceptada" else "revision_tecnica"
        if resultado["estado"] == "revision_tecnica":
            resultado["error"] = {
                "codigo": "salida_rechazada",
                "mensaje": traza.get("temp:motivo_control") or "Salida no validada",
            }
    except (TimeoutError, asyncio.TimeoutError):  # distintos hasta Python 3.10
        resultado["estado"] = "error_ejecucion"
        resultado["error"] = {
            "codigo": "tiempo_agotado",
            "mensaje": "El agente supero el tiempo limite",
        }
    except LlmCallsLimitExceededError:
        resultado["estado"] = "error_ejecucion"
        resultado["error"] = {
            "codigo": "limite_llamadas",
            "mensaje": "El agente agoto el limite de llamadas al modelo",
        }
    except Exception as exc:
        resultado["estado"] = "error_ejecucion"
        resultado["reporte"] = None
        resultado["error"] = _error_seguro(exc)
    finally:
        resultado["auditoria"].update(
            herramientas=traza.get(CLAVE_LLAMADAS) or [],
            registros_consultados=sorted((traza.get(CLAVE_CONSULTADOS) or {}).keys()),
            validacion_salida=traza.get("temp:validacion_salida", "pendiente"),
            tokens_entrada=tokens_entrada if hay_uso else None,
            tokens_salida=tokens_salida if hay_uso else None,
            latencia_ms=round((time.perf_counter() - inicio) * 1000),
        )
        try:
            await asyncio.wait_for(runner.close(), timeout=5)
        except Exception:
            if resultado["estado"] == "ok":
                resultado["estado"] = "error_ejecucion"
                resultado["reporte"] = None
                resultado["error"] = {
                    "codigo": "error_cierre",
                    "mensaje": "No se pudo cerrar limpiamente el Runner de ADK",
                }
    return resultado
