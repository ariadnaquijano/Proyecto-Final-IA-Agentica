"""Revisa con el agente 3 una propuesta del agente 2 y pide la decisión en la terminal.

    python revisar_propuesta.py sobre_bernardo.json
    python revisar_propuesta.py sobre_bernardo.json --sin-decidir   # se queda en pendiente_aprobacion
    cat sobre_bernardo.json | python revisar_propuesta.py -

Acepta el sobre completo del agente 2, solo su propuesta o un caso en el formato propio.
Imprime el resultado en JSON. Necesita GOOGLE_API_KEY en revision_agent/.env.
"""

import argparse
import asyncio
import json
import sys
import warnings
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent


def preguntar(info: dict) -> dict:
    print("\n" + info["texto"] + "\n", file=sys.stderr)
    respuesta = input("¿Aprueba? (s/n): ").strip().lower()
    persona = input("Su nombre: ").strip()
    comentario = input("Comentario (obligatorio si rechaza): ").strip()
    return {"aprobar": respuesta in ("s", "si", "sí"), "persona": persona, "comentario": comentario}


def main():
    warnings.simplefilter("ignore")
    ap = argparse.ArgumentParser(description="Revisa una propuesta del agente 2 con el agente 3.")
    ap.add_argument("archivo", help="JSON del agente 2, o - para leer de la entrada estándar")
    ap.add_argument("--sin-decidir", action="store_true", help="no pide la decisión; queda pendiente")
    ap.add_argument("--modelo", help="nombre del modelo de Gemini; por defecto AGENT_MODEL")
    ap.add_argument("--timeout", type=float, default=300, help="segundos de trabajo del agente; la espera de la decisión no cuenta")
    args = ap.parse_args()

    load_dotenv(RAIZ / "revision_agent" / ".env")
    texto = sys.stdin.read() if args.archivo == "-" else Path(args.archivo).read_text(encoding="utf-8")

    from revision_agent.servicio import revisar_propuesta
    resultado = asyncio.run(revisar_propuesta(texto, decidir=None if args.sin_decidir else preguntar,
                                              modelo=args.modelo, tiempo_limite=args.timeout))
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    sys.exit(0 if resultado["estado"] not in ("error_ejecucion", "formato_invalido", "no_revisable") else 2)


if __name__ == "__main__":
    main()
