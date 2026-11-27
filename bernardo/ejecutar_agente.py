"""Procesa un reporte JSON con Gemini y emite el contrato de integración v1."""

import argparse
import asyncio
import json
from pathlib import Path
import sys

from dotenv import load_dotenv

from gestion_pendientes.servicio import procesar_reporte


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reporte", help="Ruta del reporte, o - para leer stdin")
    parser.add_argument("--salida", type=Path, help="Archivo nuevo; por defecto escribe JSON en stdout")
    parser.add_argument("--modelo", help="Modelo de Gemini; por defecto usa MODELO_GEMINI")
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--max-llamadas", type=int, default=6)
    args = parser.parse_args()
    if args.salida and args.salida.exists():
        parser.error("El archivo de salida ya existe; elige otro nombre")
    load_dotenv(Path(__file__).with_name(".env"), override=False)
    try:
        texto = sys.stdin.read() if args.reporte == "-" else Path(args.reporte).read_text(encoding="utf-8")
        resultado = asyncio.run(procesar_reporte(texto, modelo=args.modelo, tiempo_limite=args.timeout, max_llm_calls=args.max_llamadas))
        contenido = json.dumps(resultado, ensure_ascii=False, indent=2) + "\n"
        if args.salida:
            with args.salida.open("x", encoding="utf-8") as salida:
                salida.write(contenido)
        else:
            print(contenido, end="")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0 if resultado["estado"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
