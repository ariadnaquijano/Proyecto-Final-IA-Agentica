"""Función de entrada del agente 3 para la cadena de agentes.

El código que une los agentes llama a `revisar_propuesta` con lo que regresó el agente 2:

    resultado = await revisar_propuesta(sobre_de_bernardo, decidir=preguntar_a_la_persona)

- `entrada`: el sobre completo del agente 2 (recomendado: así se revisan su versión y su estado),
  solo su propuesta, o un caso en el formato propio. Puede ser dict o texto JSON.
- `decidir`: función que recibe lo que debe ver la persona y regresa su decisión:
  {"aprobar": bool, "persona": str, "comentario": str}. Puede ser normal o async.
  Si no se pasa, la revisión se detiene en "pendiente_aprobacion" y la persona decide después
  con `decidir_caso`. En ningún caso se escribe una tarea sin esa decisión.

El tiempo límite cuenta el trabajo del agente, no la espera de la persona. Una vez que la persona
decide, su decisión se aplica aunque el modelo falle después: lo normal es que la aplique la
confirmación de ADK y, si esa vuelta no termina, la aplica el código con la misma función.

El resultado sale de la base, no del texto del modelo: estado del caso, revisión del agente,
tarea creada (si hubo), errores y auditoría (herramientas, tokens, latencia).
"""

import asyncio
import inspect
import json
import time
import uuid

from google.adk.agents.run_config import RunConfig
from google.adk.runners import InMemoryRunner
from google.genai import types

from revision import adaptador, db, flujo

from .agent import AGENT_MODEL, crear_agente
from .herramientas import (LLAVE_CASO_PROPUESTO, LLAVE_RUTA_DB, aplicar_decision, ruta_base,
                           solicitud_de_aprobacion)

VERSION = "1.0"
CONFIRMACION = "adk_request_confirmation"
APP = "revision_agent"
USUARIO = "cadena"
MENSAJE = "Revisa el caso que dejó el agente anterior."


class DecisionInvalida(ValueError):
    """`decidir` no regresó una decisión utilizable. No se escribe nada."""


def _resultado(id_caso, estado, inicio, **extra) -> dict:
    base = {"version_contrato": VERSION, "id_ejecucion": str(uuid.uuid4()), "id_caso": id_caso,
            "estado": estado, "revision": None, "tarea": None, "errores": [], "observaciones": [],
            "respuesta_agente": "",
            "auditoria": {"modelo": None, "herramientas": [], "llamadas_al_modelo": 0,
                          "tokens_entrada": 0, "tokens_salida": 0,
                          "espera_decision_ms": 0, "aprobacion_pedida_por": None,
                          "decision_aplicada_por": None, "latencia_ms": 0}}
    auditoria = extra.pop("auditoria", None)
    base.update(extra)
    if auditoria:
        base["auditoria"].update(auditoria)
    # La latencia mide al agente. El tiempo que tardó la persona en decidir va aparte.
    total = round((time.perf_counter() - inicio) * 1000)
    base["auditoria"]["latencia_ms"] = max(0, total - base["auditoria"]["espera_decision_ms"])
    return base


async def revisar_propuesta(entrada, *, decidir=None, modelo=None, ruta_db=None,
                            tiempo_limite: float = 120, max_llm_calls: int = 12) -> dict:
    """Revisa una propuesta del agente 2 con el agente 3 y, si hay decisión, la aplica.

    Args:
        entrada: sobre o propuesta del agente 2, o caso propio (dict o JSON).
        decidir: cómo decide la persona (ver arriba). Sin ella, se queda en pendiente_aprobacion.
        modelo: nombre de Gemini o un modelo simulado (pruebas). Por defecto AGENT_MODEL.
        ruta_db: base de trabajo; por defecto la de REVISION_DB o base_trabajo.db.
        tiempo_limite: segundos para el trabajo del agente (modelo y herramientas). La espera de
            `decidir` no cuenta: la persona puede tardar lo que necesite.
        max_llm_calls: tope de llamadas al modelo, para cortar ciclos.

    Returns:
        dict con "estado": no_revisable | formato_invalido | conflicto | bloqueada |
        cerrado_sin_tarea | cerrado_con_observacion | revision_humana | pendiente_aprobacion |
        aprobada | rechazada | error_ejecucion.
    """
    inicio = time.perf_counter()

    # 1. Lo que no necesita modelo: que sea JSON y que el agente 2 haya terminado bien.
    try:
        datos = json.loads(entrada) if isinstance(entrada, str) else entrada
        caso = adaptador.normalizar(datos)
    except json.JSONDecodeError as e:
        return _resultado(None, "formato_invalido", inicio, errores=[f"La entrada no es JSON válido: {e}"])
    except adaptador.NoEsPropuesta as e:
        return _resultado(None, "no_revisable", inicio, errores=[str(e)])
    id_caso = caso.get("id_caso") if isinstance(caso, dict) else None

    base_ejecucion = ruta_base(ruta_db)

    # 2. El agente, con el caso en el estado de la sesión, como lo dejaría el agente 2.
    runner = InMemoryRunner(agent=crear_agente(modelo), app_name=APP)
    auditoria = {"modelo": modelo if isinstance(modelo, str) else (AGENT_MODEL if modelo is None
                                                                    else type(modelo).__name__),
                 "herramientas": [], "llamadas_al_modelo": 0, "tokens_entrada": 0, "tokens_salida": 0,
                 "espera_decision_ms": 0, "aprobacion_pedida_por": None, "decision_aplicada_por": None}
    respuestas_recibir, texto_final, avisos = [], [], []
    restante = float(tiempo_limite)
    configuracion = RunConfig(max_llm_calls=max_llm_calls)

    async def vuelta(sesion, mensaje) -> list:
        """Una pasada del agente. Regresa las confirmaciones que pidió."""
        pedidos = []
        async for evento in runner.run_async(user_id=USUARIO, session_id=sesion.id,
                                             new_message=mensaje, run_config=configuracion):
            uso = getattr(evento, "usage_metadata", None)
            if uso:
                auditoria["llamadas_al_modelo"] += 1
                auditoria["tokens_entrada"] += uso.prompt_token_count or 0
                auditoria["tokens_salida"] += ((uso.candidates_token_count or 0)
                                               + (getattr(uso, "thoughts_token_count", 0) or 0))
            for fc in evento.get_function_calls():
                if fc.name == CONFIRMACION:
                    pedidos.append(fc)
                else:
                    auditoria["herramientas"].append(fc.name)
            for fr in evento.get_function_responses():
                if fr.name == "recibir_caso":
                    respuestas_recibir.append(fr.response)
            if evento.author != "user" and evento.content and evento.content.parts:
                texto_final.extend(p.text for p in evento.content.parts if p.text)
        return pedidos

    async def trabajar(sesion, mensaje) -> list:
        """Una pasada con el tiempo que queda. Solo aquí corre el reloj del tiempo límite."""
        nonlocal restante
        t0 = time.perf_counter()
        try:
            return await asyncio.wait_for(vuelta(sesion, mensaje), timeout=max(restante, 0.001))
        finally:
            restante -= time.perf_counter() - t0

    async def preguntar(texto) -> dict:
        """La decisión de la persona. Su espera no cuenta en el tiempo límite ni en la latencia."""
        t0 = time.perf_counter()
        try:
            decision = decidir({"id_caso": id_caso, "texto": texto})
            if inspect.isawaitable(decision):
                decision = await decision
        finally:
            auditoria["espera_decision_ms"] += round((time.perf_counter() - t0) * 1000)
        if not isinstance(decision, dict) or type(decision.get("aprobar")) is not bool:
            raise DecisionInvalida("La aprobación requiere un booleano explícito")
        return {"aprobar": decision["aprobar"], "persona": str(decision.get("persona") or ""),
                "comentario": str(decision.get("comentario") or "")}

    def error(mensaje):
        return _resultado(id_caso, "error_ejecucion", inicio, auditoria=auditoria, errores=[mensaje])

    decision = None
    try:
        sesion = await runner.session_service.create_session(
            app_name=APP, user_id=USUARIO, state={LLAVE_CASO_PROPUESTO: datos, LLAVE_RUTA_DB: str(base_ejecucion)})
        try:
            pedidos = await trabajar(sesion, types.Content(role="user", parts=[types.Part(text=MENSAJE)]))
        except asyncio.TimeoutError:
            return error(f"La revisión pasó de {tiempo_limite} s. No se registró ninguna tarea "
                         "que no estuviera aprobada.")
        except Exception as e:  # el mensaje crudo del proveedor puede traer datos de la cuenta
            return error(f"Falló la ejecución ({type(e).__name__}). Revisa la conexión, la llave "
                         "y el límite de llamadas.")

        if decidir is not None:
            try:
                if pedidos:
                    # Camino normal: el agente llamó a registrar_tarea y ADK pidió la confirmación.
                    pedido = pedidos[0]
                    auditoria["aprobacion_pedida_por"] = "agente"
                    decision = await preguntar(((pedido.args or {}).get("toolConfirmation") or {}).get("hint", ""))
                    respuesta = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
                        id=pedido.id, name=CONFIRMACION,
                        response={"confirmed": decision["aprobar"],
                                  "payload": {"aprobada_por": decision["persona"],
                                              "comentario": decision["comentario"]}}))])
                    try:
                        await trabajar(sesion, respuesta)
                    except Exception as e:  # incluye el tiempo límite: la decisión ya está tomada
                        avisos.append(f"El modelo no terminó después de la decisión ({type(e).__name__}).")
                else:
                    # El agente guardó su revisión pero no pidió la aprobación: la pide el código,
                    # con el mismo texto y las mismas reglas que la herramienta.
                    conn = db.conectar(base_ejecucion)
                    try:
                        texto, _ = solicitud_de_aprobacion(conn, id_caso) if isinstance(id_caso, str) else (None, [])
                    finally:
                        conn.close()
                    if texto is not None:
                        auditoria["aprobacion_pedida_por"] = "codigo"
                        avisos.append("El agente guardó su revisión y no pidió la aprobación. La pidió el código.")
                        decision = await preguntar(texto)
            except DecisionInvalida:
                return error("La decisión no es válida: `decidir` debe regresar {\"aprobar\": true o false, ...}. "
                             "No se registró nada y el caso sigue en pendiente_aprobacion.")
            except Exception as e:
                return error(f"Falló la función que pide la decisión ({type(e).__name__}). "
                             "No se registró nada y el caso sigue en pendiente_aprobacion.")

        if decision is not None:
            # Lo que la persona decidió se aplica una sola vez. Si la confirmación de ADK ya lo
            # aplicó, el caso ya no está pendiente y aquí no pasa nada.
            conn = db.conectar(base_ejecucion)
            try:
                pendiente = flujo.detalle(conn, id_caso)
                if pendiente and pendiente["estado"] == "pendiente_aprobacion":
                    aplicada = aplicar_decision(conn, id_caso, decision["aprobar"], decision["persona"],
                                                decision["comentario"])
                    if aplicada["resultado"] == "falta_dato":
                        avisos.extend(aplicada["errores"])
                    auditoria["decision_aplicada_por"] = "codigo"
                    avisos.append("La decisión de la persona se aplicó por código, con la misma función "
                                  "que usa la confirmación.")
                elif auditoria["aprobacion_pedida_por"] == "agente":
                    auditoria["decision_aplicada_por"] = "confirmacion_adk"
            finally:
                conn.close()
    finally:
        await runner.close()

    # 3. El resultado se lee de la base: es lo que de verdad quedó registrado.
    conn = db.conectar(base_ejecucion)
    try:
        d = flujo.detalle(conn, id_caso) if isinstance(id_caso, str) else None
    finally:
        conn.close()
    respuesta = "\n".join(t for t in texto_final if t).strip()
    if d is None:  # no se guardó: formato inválido, sin caso o el agente no llamó a recibir_caso
        r = respuestas_recibir[-1] if respuestas_recibir else {}
        return _resultado(id_caso, r.get("resultado", "error_ejecucion"), inicio, auditoria=auditoria,
                          errores=r.get("errores") or ([] if r else ["El agente no recibió el caso."]),
                          respuesta_agente=respuesta)
    errores = list(d["errores"])
    if respuestas_recibir and respuestas_recibir[-1].get("resultado") == "conflicto":
        return _resultado(id_caso, "conflicto", inicio, auditoria=auditoria, respuesta_agente=respuesta,
                          errores=respuestas_recibir[-1].get("errores", []))
    if d["estado"] == "en_revision":
        # El modelo se detuvo antes de guardar su revisión. No hay nada que aprobar todavía.
        return _resultado(id_caso, "error_ejecucion", inicio, auditoria=auditoria, respuesta_agente=respuesta,
                          errores=["El agente no terminó la revisión de coherencia: el caso quedó en "
                                   "en_revision, sin aprobación pedida y sin tarea. Se puede enviar de nuevo."])
    return _resultado(id_caso, d["estado"], inicio, auditoria=auditoria, revision=d["revision"],
                      tarea=d["tarea"], errores=errores, observaciones=list(d["observaciones"]) + avisos,
                      respuesta_agente=respuesta)


def decidir_caso(id_caso: str, aprobar: bool, persona: str, comentario: str = "", ruta_db=None) -> dict:
    """La decisión de la persona sobre un caso en pendiente_aprobacion, tomada fuera de la sesión.

    Usa la misma función que la confirmación de adk web: vuelve a aplicar las reglas, exige nombre
    y, si rechaza, motivo; crea a lo más una tarea y deja todo en la bitácora.
    """
    conn = db.conectar(ruta_db or ruta_base())
    try:
        return flujo.decidir(conn, id_caso, aprobar, persona, comentario)
    finally:
        conn.close()
