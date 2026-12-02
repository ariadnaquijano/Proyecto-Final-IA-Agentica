"""CLI del Agente 1: ejecuta un caso y opcionalmente lo entrega a Bernardo."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import sys

from dotenv import load_dotenv


RAIZ = Path(__file__).resolve().parent
load_dotenv(RAIZ / "agente_seguimiento" / ".env", override=False)

from agente_seguimiento.integracion import investigar_y_entregar_a_bernardo
from agente_seguimiento.servicio import investigar_caso


def _leer_entrada(ruta: str) -> str:
    if ruta == "-":
        return sys.stdin.read()
    return Path(ruta).read_text(encoding="utf-8")


def _guardar_nuevo(ruta: str, resultado: dict) -> None:
    destino = Path(ruta)
    if destino.exists():
        raise FileExistsError(f"No se sobrescribe el archivo existente: {destino}")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


async def _ejecutar(args):
    caso = _leer_entrada(args.caso)
    comunes = {
        "modelo": args.modelo,
        "ruta_db": args.db,
        "tiempo_limite": args.timeout,
        "max_llm_calls": args.max_llamadas,
    }
    if args.bernardo:
        return await investigar_y_entregar_a_bernardo(
            caso,
            modelo_ariadna=args.modelo,
            modelo_bernardo=args.modelo,
            ruta_db=args.db,
            tiempo_limite=args.timeout,
            max_llm_calls=args.max_llamadas,
        )
    return await investigar_caso(caso, **comunes)


def main() -> int:
    parser = argparse.ArgumentParser(description="Investiga un caso con el Agente 1 de Ariadna")
    parser.add_argument("caso", help="Archivo JSON o - para stdin")
    parser.add_argument("--salida", help="Guarda el sobre JSON en un archivo nuevo")
    parser.add_argument("--db", help="Ruta opcional a seguimiento.db")
    parser.add_argument("--modelo", help="Modelo Gemini; por defecto MODELO_GEMINI o gemini-3.5-flash-lite")
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--max-llamadas", type=int, default=8)
    parser.add_argument("--bernardo", action="store_true", help="Entrega el reporte valido a procesar_reporte")
    args = parser.parse_args()

    try:
        resultado = asyncio.run(_ejecutar(args))
        texto = json.dumps(resultado, ensure_ascii=False, indent=2)
        print(texto)
        if args.salida:
            _guardar_nuevo(args.salida, resultado)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": type(exc).__name__, "mensaje": str(exc)}, ensure_ascii=False))
        return 2
    estado = resultado.get("ariadna", resultado).get("estado")
    return 0 if estado == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
