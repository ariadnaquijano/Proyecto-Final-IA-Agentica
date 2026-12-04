"""Ejecuta los tres agentes y solicita aprobación humana en terminal."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent


def preguntar(info):
    print(info["texto"], file=sys.stderr)
    while True:
        print("¿Apruebas registrar esta tarea? [s/n]: ", end="", file=sys.stderr, flush=True)
        respuesta = input().strip().lower()
        if respuesta in {"s", "n"}:
            break
    print("Nombre de quien decide: ", end="", file=sys.stderr, flush=True)
    persona = input().strip()
    print("Comentario (obligatorio al rechazar o al aprobar contra la recomendación del agente): ",
          end="", file=sys.stderr, flush=True)
    comentario = input().strip()
    return {"aprobar": respuesta == "s", "persona": persona, "comentario": comentario}


def mostrar(etapa, r):
    """Al terminar cada agente, dice qué hizo: herramientas, resultado, tokens y tiempo."""
    from flujo_equipo import resumen_de_etapa
    s = resumen_de_etapa(etapa, r)
    lineas = [f"\n== Agente {s['agente']}: {s['estado']} =="]
    if s.get("error"):
        lineas.append(f"   error: {s['error'].get('codigo')}. {s['error'].get('mensaje', '')}")
    if etapa == "ariadna":
        lineas += [f"   herramientas: {', '.join(s['herramientas']) or 'ninguna'}",
                   f"   conclusión: {s['conclusion']}; evidencia: {', '.join(s['evidencia']) or 'ninguna'}"]
        if s["datos_faltantes"]:
            lineas.append(f"   datos faltantes: {'; '.join(s['datos_faltantes'])}")
    elif etapa == "bernardo":
        for c in s["consultas_al_manual"]:
            lineas.append(f"   manual ({c['busqueda'] or 'sin dato'}): «{c['pregunta']}» -> {', '.join(c['apartados']) or 'nada'}")
        lineas.append(f"   decisión: {s['decision']}" + (f"; acción: {s['accion']} sobre "
                      f"{s['registro_objetivo']['tipo']} {s['registro_objetivo']['id']}" if s.get("registro_objetivo") else ""))
        if s.get("motivo"):
            lineas.append(f"   motivo: {s['motivo']}")
    else:
        lineas.append(f"   herramientas: {', '.join(s['herramientas']) or 'ninguna'}")
        if s.get("veredicto"):
            lineas.append(f"   veredicto: {s['veredicto']}. {' '.join(s['razones'])}")
        lineas += [f"   aviso: {t}" for t in s["advertencias"] + s["observaciones"] + s["errores"]]
        if s.get("tarea"):
            lineas.append(f"   tarea registrada: T-{s['tarea']['id_tarea']:04d}, aprobada por {s['tarea']['aprobada_por']}")
    tokens = "sin dato" if s["tokens_entrada"] is None else f"{s['tokens_entrada']} de entrada, {s['tokens_salida']} de salida"
    lineas.append(f"   modelo: {s['modelo']}; tokens: {tokens}; tiempo: {(s['latencia_ms'] or 0) / 1000:.1f} s")
    print("\n".join(lineas), file=sys.stderr, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("caso", type=Path, help="JSON con id_caso, id_paciente e id_seguimiento")
    parser.add_argument("--modelo", help="Modelo de los tres agentes; por defecto MODELO_GEMINI o gemini-3.5-flash-lite")
    parser.add_argument("--db", type=Path, help="Base de trabajo persistente, copiada del dataset si no existe")
    parser.add_argument("--timeout", type=float, default=180, help="Segundos de trabajo por agente; la espera de la aprobación no cuenta")
    parser.add_argument("--sin-decidir", action="store_true", help="Deja la propuesta pendiente de aprobación")
    parser.add_argument("--salida", type=Path, required=True, help="Informe JSON nuevo con las tres etapas")
    parser.add_argument("--callado", action="store_true", help="No muestra el avance de cada agente")
    args = parser.parse_args()
    if args.salida.exists():
        parser.error("El informe ya existe; elige otro nombre")
    for archivo in (RAIZ / ".env", RAIZ / "bernardo/.env", RAIZ / "agente_seguimiento/.env",
                    RAIZ / "Agente 3 - Nicolas/revision_agent/.env"):
        load_dotenv(archivo, override=False)
    from flujo_equipo import procesar_caso
    from gestion_pendientes.validacion import cargar_json
    try:
        caso = cargar_json(args.caso.read_text(encoding="utf-8"))
        resultado = asyncio.run(procesar_caso(
            caso, modelo_ariadna=args.modelo, modelo_bernardo=args.modelo, modelo_nicolas=args.modelo,
            ruta_db=args.db, tiempo_limite=args.timeout,
            decidir=None if args.sin_decidir else preguntar,
            avisar=None if args.callado else mostrar))
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        with args.salida.open("x", encoding="utf-8") as archivo:
            json.dump(resultado, archivo, ensure_ascii=False, indent=2)
        print(json.dumps({"estado": resultado["estado"], "etapa": resultado["etapa"],
                          "informe": str(args.salida)}, ensure_ascii=False, indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 1 if resultado["estado"] in {"error_ejecucion", "error_entrada", "revision_tecnica", "no_revisable", "formato_invalido"} else 0


if __name__ == "__main__":
    raise SystemExit(main())
