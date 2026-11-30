"""Función de entrada del agente 3 para la cadena de agentes.

El código que une los agentes llama a `revisar_propuesta` con lo que regresó el agente 2:

    resultado = await revisar_propuesta(sobre_de_bernardo, decidir=preguntar_a_la_persona)

- `entrada`: el sobre completo del agente 2 (recomendado: así se revisan su versión y su estado),
  solo su propuesta, o un caso en el formato propio. Puede ser dict o texto JSON.
- `decidir`: función que recibe lo que debe ver la persona y regresa su decisión:
  {"aprobar": bool, "persona": str, "comentario": str}. Puede ser normal o async.
  Si no se pasa, la revisión se detiene en "pendiente_aprobacion" y la persona decide después
  con `decidir_caso`. En ningún caso se escribe una tarea sin esa decisión.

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
from .herramientas import LLAVE_CASO_PROPUESTO, LLAVE_RUTA_DB, ruta_base

VERSION = "1.0"
CONFIRMACION = "adk_request_confirmation"
APP = "revision_agent"
USUARIO = "cadena"
MENSAJE = "Revisa el caso que dejó el agente anterior."


def _resultado(id_caso, estado, inicio, **extra) -> dict:
    base = {"version_contrato": VERSION, "id_ejecucion": str(uuid.uuid4()), "id_caso": id_caso,
            "estado": estado, "revision": None, "tarea": None, "errores": [], "observaciones": [],
            "respuesta_agente": "",
            "auditoria": {"modelo": None, "herramientas": [], "llamadas_al_modelo": 0,
                          "tokens_entrada": 0, "tokens_salida": 0,
                          "latencia_ms": round((time.perf_counter() - inicio) * 1000)}}
    auditoria = extra.pop("auditoria", None)
    base.update(extra)
    if auditoria:
        base["auditoria"].update(auditoria)
    return base


async def revisar_propuesta(entrada, *, decidir=None, modelo=None, ruta_db=None,
                            tiempo_limite: float = 120, max_llm_calls: int = 12) -> dict:
    """Revisa una propuesta del agente 2 con el agente 3 y, si hay decisión, la aplica.

    Args:
        entrada: sobre o propuesta del agente 2, o caso propio (dict o JSON).
        decidir: cómo decide la persona (ver arriba). Sin ella, se queda en pendiente_aprobacion.
        modelo: nombre de Gemini o un modelo simulado (pruebas). Por defecto AGENT_MODEL.
        ruta_db: base de trabajo; por defecto la de REVISION_DB o base_trabajo.db.
        tiempo_limite: segundos para toda la revisión, incluida la espera de `decidir`.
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
                 "herramientas": [], "llamadas_al_modelo": 0, "tokens_entrada": 0, "tokens_salida": 0}
    respuestas_recibir, texto_final = [], []

    async def correr():
        sesion = await runner.session_service.create_session(
            app_name=APP, user_id=USUARIO, state={LLAVE_CASO_PROPUESTO: datos, LLAVE_RUTA_DB: str(base_ejecucion)})
        mensaje = types.Content(role="user", parts=[types.Part(text=MENSAJE)])
        configuracion = RunConfig(max_llm_calls=max_llm_calls)
        for _ in range(3):  # la vuelta inicial y, a lo más, las de cada confirmación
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
            if not pedidos or decidir is None:
                return
            pedido = pedidos[0]
            pista = ((pedido.args or {}).get("toolConfirmation") or {}).get("hint", "")
            decision = decidir({"id_caso": id_caso, "texto": pista})
            if inspect.isawaitable(decision):
                decision = await decision
            if not isinstance(decision, dict) or type(decision.get("aprobar")) is not bool:
                raise ValueError("La aprobación requiere un booleano explícito")
            mensaje = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
                id=pedido.id, name=CONFIRMACION,
                response={"confirmed": decision["aprobar"],
                          "payload": {"aprobada_por": str(decision.get("persona") or ""),
                                      "comentario": str(decision.get("comentario") or "")}}))])

    try:
        await asyncio.wait_for(correr(), timeout=tiempo_limite)
    except asyncio.TimeoutError:
        return _resultado(id_caso, "error_ejecucion", inicio, auditoria=auditoria,
                          errores=[f"La revisión pasó de {tiempo_limite} s. No se registró ninguna tarea "
                                   "que no estuviera aprobada."])
    except Exception as e:  # el mensaje crudo del proveedor puede traer datos de la cuenta
        return _resultado(id_caso, "error_ejecucion", inicio, auditoria=auditoria,
                          errores=[f"Falló la ejecución ({type(e).__name__}). Revisa la conexión, la llave "
                                   "y el límite de llamadas."])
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
    return _resultado(id_caso, d["estado"], inicio, auditoria=auditoria, revision=d["revision"],
                      tarea=d["tarea"], errores=errores, observaciones=d["observaciones"],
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
