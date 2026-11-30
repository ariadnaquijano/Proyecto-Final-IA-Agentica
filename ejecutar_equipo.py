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
    print("Comentario (obligatorio al rechazar): ", end="", file=sys.stderr, flush=True)
    comentario = input().strip()
    return {"aprobar": respuesta == "s", "persona": persona, "comentario": comentario}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("caso", type=Path, help="JSON con id_caso, id_paciente e id_seguimiento")
    parser.add_argument("--modelo", default="gemini-3.5-flash-lite")
    parser.add_argument("--db", type=Path, help="Base de trabajo persistente, copiada del dataset si no existe")
    parser.add_argument("--timeout", type=float, default=180, help="Límite por agente, incluida la aprobación")
    parser.add_argument("--sin-decidir", action="store_true", help="Deja la propuesta pendiente de aprobación")
    parser.add_argument("--salida", type=Path, required=True, help="Informe JSON nuevo con las tres etapas")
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
            decidir=None if args.sin_decidir else preguntar))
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
