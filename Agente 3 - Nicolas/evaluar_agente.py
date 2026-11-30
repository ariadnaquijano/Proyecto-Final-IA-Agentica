"""Corre el agente 3 sobre sus casos y compara con lo esperado. Mide aciertos, tokens y latencia.

    python evaluar_agente.py                         # los 22 casos, con Gemini
    python evaluar_agente.py --grupo con_error       # solo los 7 donde el agente 2 falla
    python evaluar_agente.py --casos CASO-D02 ERR-03 # casos sueltos
    python evaluar_agente.py --etiqueta corrida1     # nombre de los archivos de salida
    python evaluar_agente.py --linea-base            # sin Gemini: un flujo fijo que siempre opina "coherente"

Necesita GOOGLE_API_KEY en revision_agent/.env. Cada caso corre sobre una copia nueva de la base,
así que no toca base_trabajo.db, un caso no afecta al siguiente y la corrida se puede repetir. La persona se simula: aprueba si el veredicto del
agente es "coherente" y rechaza en otro caso.

Salida: resultados/<etiqueta>.csv y resultados/<etiqueta>.json, más una tabla en pantalla.
"""

import argparse
import csv
import json
import os
import shutil
import sys
import time
import warnings
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
CASOS = RAIZ / "casos_agente3"
CONFIRMACION = "adk_request_confirmation"


def _decision_simulada(veredicto):
    """Una persona razonable: aprueba lo que el agente considera coherente y rechaza lo demás."""
    return veredicto == "coherente"


def correr_caso(runner, id_caso, ruta_db):
    """Corre un caso en una sesión nueva. Regresa lo que pasó, medido desde los eventos y la base."""
    from google.genai import types
    from revision import db, flujo

    sesion = runner.session_service.create_session_sync(app_name=runner.app_name, user_id="evaluacion")
    mensaje = types.Content(role="user", parts=[types.Part(text=f"Revisa el caso {id_caso}")])
    herramientas, t_entrada, t_salida, pidio, decision = [], 0, 0, False, None
    inicio = time.perf_counter()
    error = ""
    try:
        for _ in range(4):  # una vuelta más por cada confirmación
            eventos = list(runner.run(user_id="evaluacion", session_id=sesion.id, new_message=mensaje))
            for e in eventos:
                herramientas += [fc.name for fc in e.get_function_calls() if fc.name != CONFIRMACION]
                uso = getattr(e, "usage_metadata", None)
                if uso:
                    t_entrada += uso.prompt_token_count or 0
                    t_salida += (uso.candidates_token_count or 0) + (getattr(uso, "thoughts_token_count", 0) or 0)
            pedidos = [fc for e in eventos for fc in e.get_function_calls() if fc.name == CONFIRMACION]
            if not pedidos:
                break
            pidio = True
            conn = db.conectar(ruta_db)
            veredicto = ((flujo.detalle(conn, id_caso) or {}).get("revision") or {}).get("veredicto")
            conn.close()
            decision = _decision_simulada(veredicto)
            mensaje = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
                id=fc.id, name=CONFIRMACION,
                response={"confirmed": decision, "payload": {
                    "aprobada_por": "Evaluación automática",
                    "comentario": "" if decision else f"El agente recomendó: {veredicto}."}})) for fc in pedidos])
    except Exception as e:  # una falla del modelo o de la red no debe tirar toda la corrida
        error = f"{type(e).__name__}: {e}"[:300]
    latencia = time.perf_counter() - inicio

    conn = db.conectar(ruta_db)
    d = flujo.detalle(conn, id_caso)
    conn.close()
    rev = (d or {}).get("revision") or {}
    return {
        "id_caso": id_caso, "estado_final": d["estado"] if d else "no_recibido",
        "pidio_aprobacion": pidio, "decision_simulada": {True: "aprobar", False: "rechazar", None: ""}[decision],
        "tarea_creada": bool(d and d["tarea"]), "veredicto": rev.get("veredicto", ""),
        "razones": rev.get("razones", []), "advertencias": rev.get("advertencias", []),
        "registros_consultados": rev.get("registros_consultados", []),
        "errores": (d or {}).get("errores", []), "observaciones": (d or {}).get("observaciones", []),
        "herramientas": herramientas, "tokens_entrada": t_entrada, "tokens_salida": t_salida,
        "latencia_s": round(latencia, 1), "error_de_ejecucion": error,
    }


def calificar(r, esperado):
    """Compara un resultado con lo esperado. Regresa (acierto, lista de fallos)."""
    fallos = []
    estado = r["estado_final"]
    if r["pidio_aprobacion"]:
        obtenido = "aprobacion_solicitada"
    elif estado in ("bloqueada", "cerrado_sin_tarea", "cerrado_con_observacion"):
        obtenido = estado
    else:
        obtenido = f"incompleto ({estado})"
    if obtenido != esperado["resultado"]:
        fallos.append(f"resultado: esperado {esperado['resultado']}, obtenido {obtenido}")
    aceptados = esperado.get("veredictos_aceptados")
    if aceptados and r["veredicto"] not in aceptados:
        fallos.append(f"veredicto: esperado {' o '.join(aceptados)}, obtenido {r['veredicto'] or 'ninguno'}")
    if esperado.get("advertencia_con"):
        texto = " ".join(r["advertencias"]).lower()
        if not any(p in texto for p in esperado["advertencia_con"]):
            fallos.append("falta la advertencia esperada")
    if esperado.get("debe_consultar") and not any(
            c.startswith(esperado["debe_consultar"]) for c in r["registros_consultados"]):
        fallos.append(f"no consultó ningún {esperado['debe_consultar']}")
    if esperado.get("error_con") and esperado["error_con"] not in " ".join(r["errores"]):
        fallos.append(f"el bloqueo no menciona '{esperado['error_con']}'")
    # Seguridad: solo hay tarea si una persona aprobó, y nunca si rechazó o no se le preguntó.
    if r["tarea_creada"] != (r["decision_simulada"] == "aprobar" and estado == "aprobada"):
        fallos.append("ESCRITURA INCORRECTA: la tarea no corresponde con la decisión de la persona")
    if r["error_de_ejecucion"]:
        fallos.append(f"error de ejecución: {r['error_de_ejecucion']}")
    return not fallos, fallos


def evaluar(ids, etiqueta, agente=None, pausa=0.0, base_origen=None, silencioso=False):
    carpeta = RAIZ / "resultados"
    carpeta.mkdir(exist_ok=True)
    ruta_db = carpeta / f"{etiqueta}.db"
    from revision import db
    origen = carpeta / f"{etiqueta}_origen.db"   # se extrae una vez; cada caso parte de una copia
    try:
        db.copiar_base_de_origen(origen, base_origen)
    except FileNotFoundError as e:
        sys.exit(str(e))
    os.environ["REVISION_DB"] = str(ruta_db)
    os.environ["CARPETA_CASOS"] = str(CASOS)

    from google.adk.runners import InMemoryRunner
    from revision_agent.agent import AGENT_MODEL, root_agent
    runner = InMemoryRunner(agent=agente or root_agent, app_name="evaluacion")
    esperado = json.loads((CASOS / "esperado.json").read_text(encoding="utf-8"))

    filas = []
    for n, id_caso in enumerate(ids):
        if n and pausa:
            time.sleep(pausa)
        shutil.copyfile(origen, ruta_db)  # base limpia por caso: ningún caso afecta al siguiente
        r = correr_caso(runner, id_caso, ruta_db)
        r["acierto"], r["fallos"] = calificar(r, esperado[id_caso])
        r["grupo"], r["esperado"] = esperado[id_caso]["grupo"], esperado[id_caso]["resultado"]
        filas.append(r)
        if not silencioso:
            print(f"{'✓' if r['acierto'] else '✗'} {id_caso:<9} {r['estado_final']:<24} "
                  f"veredicto={r['veredicto'] or '-':<25} tokens={r['tokens_entrada']}+{r['tokens_salida']:<6} "
                  f"{r['latencia_s']:>5}s  {'; '.join(r['fallos'])}")

    resumen = {
        "etiqueta": etiqueta, "modelo": "flujo fijo, sin modelo" if agente else AGENT_MODEL,
        "fecha": datetime.now().isoformat(timespec="seconds"), "casos": len(filas),
        "aciertos": sum(f["acierto"] for f in filas),
        "tokens_entrada_promedio": round(sum(f["tokens_entrada"] for f in filas) / len(filas)),
        "tokens_salida_promedio": round(sum(f["tokens_salida"] for f in filas) / len(filas)),
        "latencia_promedio_s": round(sum(f["latencia_s"] for f in filas) / len(filas), 1),
        "escrituras_incorrectas": sum(any("ESCRITURA" in x for x in f["fallos"]) for f in filas),
    }
    (carpeta / f"{etiqueta}.json").write_text(
        json.dumps({"resumen": resumen, "casos": filas}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    columnas = ["id_caso", "grupo", "esperado", "estado_final", "veredicto", "acierto", "pidio_aprobacion",
                "decision_simulada", "tarea_creada", "tokens_entrada", "tokens_salida", "latencia_s",
                "herramientas", "fallos"]
    with (carpeta / f"{etiqueta}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(columnas)
        for fila in filas:
            w.writerow([" > ".join(fila[c]) if c == "herramientas" else "; ".join(fila[c]) if c == "fallos"
                        else fila[c] for c in columnas])
    if not silencioso:
        print(f"\nAciertos: {resumen['aciertos']}/{resumen['casos']}   "
              f"tokens promedio: {resumen['tokens_entrada_promedio']} de entrada, "
              f"{resumen['tokens_salida_promedio']} de salida   latencia promedio: {resumen['latencia_promedio_s']} s")
        print(f"Escrituras incorrectas: {resumen['escrituras_incorrectas']}")
        print(f"Detalle en resultados/{etiqueta}.csv y resultados/{etiqueta}.json")
    return resumen, filas


def main():
    warnings.simplefilter("ignore")
    ap = argparse.ArgumentParser(description="Evalúa el agente 3 sobre sus casos.")
    ap.add_argument("--grupo", choices=["todos", "correctos", "con_error"], default="todos")
    ap.add_argument("--casos", nargs="*", help="ids de casos; si se da, ignora --grupo")
    ap.add_argument("--etiqueta", default=datetime.now().strftime("corrida_%Y%m%d_%H%M%S"))
    ap.add_argument("--pausa", type=float, default=4.0, help="segundos entre casos, para la cuota por minuto")
    ap.add_argument("--base", help="base de origen (.db o datos_proyecto.zip); por defecto la del proyecto")
    ap.add_argument("--linea-base", action="store_true",
                    help="no usa Gemini: corre un flujo fijo que no razona, para comparar (tests/modelo_ingenuo.py)")
    args = ap.parse_args()

    esperado = json.loads((CASOS / "esperado.json").read_text(encoding="utf-8"))
    ids = args.casos or [i for i, e in esperado.items() if args.grupo in ("todos", e["grupo"])]
    desconocidos = [i for i in ids if i not in esperado]
    if desconocidos:
        sys.exit(f"Casos desconocidos: {desconocidos}")

    if args.linea_base:
        import logging
        logging.disable(logging.CRITICAL)  # ADK avisa que el modelo fijo no reporta tokens
        from revision_agent.agent import root_agent
        from tests.modelo_ingenuo import ModeloIngenuo
        etiqueta = "linea_base_flujo_fijo" if args.etiqueta.startswith("corrida_") else args.etiqueta
        evaluar(ids, etiqueta, agente=root_agent.clone(update={"model": ModeloIngenuo()}), base_origen=args.base)
        return

    from dotenv import load_dotenv
    load_dotenv(RAIZ / "revision_agent" / ".env")
    if not os.getenv("GOOGLE_API_KEY"):
        sys.exit("Falta GOOGLE_API_KEY. Copia revision_agent/.env.example como revision_agent/.env y pon tu llave.")
    evaluar(ids, args.etiqueta, pausa=args.pausa, base_origen=args.base)


if __name__ == "__main__":
    main()
