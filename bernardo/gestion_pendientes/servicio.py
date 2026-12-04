"""Frontera pública para integrar el módulo con Ariadna y Nicolás."""

import asyncio
from copy import deepcopy
import json
import math
import time
from uuid import uuid4

from google.adk.agents.invocation_context import LlmCallsLimitExceededError
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .agent import crear_agente, nombre_del_modelo
from .errores import describir_error
from .manual import preparar_indice
from .validacion import cargar_json, contradiccion_asistencia, validar, validar_reporte, validar_integrada

VERSION_CONTRATO = "1.0"


async def procesar_reporte(reporte, *, modelo=None, tiempo_limite=60, max_llm_calls=6, estructurada=False):
    """Devuelve un sobre v1 con propuesta, error y auditoría, sin efectos externos.

    `modelo` acepta un nombre de Gemini o una instancia BaseLlm para pruebas.
    Cada llamada usa su propia sesión. No registra tareas ni contacta a compañeros.
    Los errores de configuración del llamador se expresan como ValueError.
    """
    inicio_entrada = time.perf_counter()
    if isinstance(tiempo_limite, bool) or not isinstance(tiempo_limite, (int, float)) or not math.isfinite(tiempo_limite) or tiempo_limite <= 0:
        raise ValueError("tiempo_limite debe ser un número positivo y finito")
    if type(max_llm_calls) is not int or max_llm_calls <= 0:
        raise ValueError("max_llm_calls debe ser un entero positivo")
    resultado = {
        "version_contrato": "2.0" if estructurada else VERSION_CONTRATO,
        "id_ejecucion": str(uuid4()),
        "estado": "error_entrada",
        "propuesta": None,
        "error": None,
        "auditoria": {"consultas": [], "referencias_recuperadas": [], "validacion_salida": "pendiente"},
    }
    try:
        reporte = cargar_json(reporte) if isinstance(reporte, str) else deepcopy(reporte)
        validar_reporte(reporte)
        # Comprueba también los campos adicionales de un objeto recibido por Python.
        mensaje = json.dumps(reporte, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError) as exc:
        resultado["error"] = {"codigo": "reporte_invalido", "mensaje": str(exc)}
        return resultado

    conflicto = contradiccion_asistencia(reporte)
    if conflicto:
        cita, antecedente = conflicto
        propuesta = {
            **{campo: reporte[campo] for campo in ("id_caso", "id_paciente", "id_seguimiento")},
            "decision": "revision_humana",
            "accion_propuesta": None,
            "motivo": (f"La cita {cita} figura como no asistida, pero {antecedente} registra "
                       "una consulta del mismo servicio y fecha. Se debe aclarar la contradicción."),
            "evidencia": [cita, antecedente],
            "referencias": [],
        }
        if estructurada:
            propuesta.update(accion=None, registro_objetivo=None, area_destino=None)
        (validar_integrada if estructurada else validar)(reporte, propuesta)
        resultado["estado"] = "ok"
        resultado["propuesta"] = propuesta
        resultado["auditoria"].update(
            validacion_salida="aceptada", control="contradiccion_asistencia",
            modelo=nombre_del_modelo(modelo), llamadas_al_modelo=0,
            tokens_entrada=0, tokens_salida=0,
            latencia_ms=round((time.perf_counter() - inicio_entrada) * 1000),
        )
        return resultado

    runner = None
    traza = {}
    # El índice vectorial se carga una vez por proceso y fuera del tiempo límite del caso.
    preparar_indice()
    inicio = time.perf_counter()
    uso = {"llamadas": 0, "entrada": 0, "salida": 0}

    def capturar(contexto):
        # ADK elimina las claves temp: de los eventos públicos. Se copian dentro
        # del callback, en memoria privada de esta única ejecución.
        for clave in ("consultas", "referencias", "validacion_salida", "motivo_control", "formato_respuesta"):
            traza[f"temp:{clave}"] = deepcopy(contexto.state.get(f"temp:{clave}"))

    async def ejecutar():
        nonlocal runner
        sesiones = InMemorySessionService()
        agente = crear_agente(modelo, estructurada=True) if estructurada else crear_agente(modelo)
        controlar_modelo = agente.after_model_callback
        controlar_herramienta = agente.after_tool_callback

        def observar_modelo(callback_context, llm_response):
            # Se cuenta la respuesta original: el control de salida puede sustituirla.
            consumo = getattr(llm_response, "usage_metadata", None)
            if consumo is not None and not llm_response.partial:
                uso["llamadas"] += 1
                uso["entrada"] += consumo.prompt_token_count or 0
                uso["salida"] += ((consumo.candidates_token_count or 0)
                                  + (getattr(consumo, "thoughts_token_count", 0) or 0))
            respuesta = controlar_modelo(callback_context, llm_response)
            capturar(callback_context)
            return respuesta

        def observar_herramienta(tool, args, tool_context, tool_response):
            respuesta = controlar_herramienta(tool, args, tool_context, tool_response)
            capturar(tool_context)
            return respuesta

        agente.after_model_callback = observar_modelo
        agente.after_tool_callback = observar_herramienta
        runner = Runner(agent=agente, app_name="gestion_pendientes", session_service=sesiones)
        sesion = await sesiones.create_session(app_name="gestion_pendientes", user_id="integracion",
                                               state={"contrato_estructurado": estructurada})
        finales = []
        async for evento in runner.run_async(
            user_id="integracion", session_id=sesion.id,
            new_message=types.Content(role="user", parts=[types.Part(text=mensaje)]),
            run_config=RunConfig(max_llm_calls=max_llm_calls, streaming_mode=StreamingMode.NONE),
        ):
            if evento.is_final_response() and evento.content:
                texto = "".join(p.text for p in (evento.content.parts or []) if p.text and not p.thought)
                if texto:
                    finales.append(cargar_json(texto))
        if len(finales) != 1:
            raise ValueError("Se esperaba exactamente una propuesta final")
        (validar_integrada if estructurada else validar)(reporte, finales[0])
        if traza.get("temp:validacion_salida") not in {"aceptada", "rechazada"}:
            raise ValueError("La respuesta no pasó por el control de salida")
        return finales[0]

    try:
        resultado["propuesta"] = await asyncio.wait_for(ejecutar(), timeout=tiempo_limite)
        resultado["estado"] = "ok"
        if traza.get("temp:validacion_salida") == "rechazada":
            resultado["estado"] = "revision_tecnica"
            resultado["error"] = {
                "codigo": "salida_rechazada",
                "mensaje": traza.get("temp:motivo_control", "Respuesta inválida del modelo"),
            }
    except (TimeoutError, asyncio.TimeoutError):  # distintos hasta Python 3.10
        resultado["error"] = {"codigo": "tiempo_agotado", "mensaje": "El modelo superó el tiempo límite"}
    except LlmCallsLimitExceededError:
        resultado["error"] = {"codigo": "limite_llamadas", "mensaje": "Se agotó el límite de llamadas al modelo"}
    except Exception as exc:
        # No exponer URLs de autenticación, claves ni mensajes crudos del proveedor.
        resultado["error"] = describir_error(exc)
    finally:
        if runner is not None:
            try:
                await asyncio.wait_for(runner.close(), timeout=5)
            except Exception as exc:
                resultado["propuesta"] = None
                resultado["error"] = {"codigo": "error_cierre", "mensaje": "No se pudo cerrar la ejecución", "tipo": type(exc).__name__}
    if resultado["propuesta"] is None:
        resultado["estado"] = "error_ejecucion"
    resultado["auditoria"] = {
        "consultas": traza.get("temp:consultas", []),
        "referencias_recuperadas": traza.get("temp:referencias", []),
        "validacion_salida": traza.get("temp:validacion_salida", "pendiente"),
        # Medición para el costo por agente. Sin datos de uso (modelos simulados) los tokens son null.
        "modelo": nombre_del_modelo(modelo),
        "llamadas_al_modelo": uso["llamadas"],
        "tokens_entrada": uso["entrada"] if uso["llamadas"] else None,
        "tokens_salida": uso["salida"] if uso["llamadas"] else None,
        "latencia_ms": round((time.perf_counter() - inicio) * 1000),
    }
    if traza.get("temp:formato_respuesta") is not None:
        resultado["auditoria"]["formato_respuesta"] = traza["temp:formato_respuesta"]
    return resultado
