"""Construye el índice vectorial del manual (ChromaDB) y permite probar una búsqueda.

    python ingest.py                       # indexa los apartados de gestion_pendientes/manual.json
    python ingest.py --probar "pregunta"   # apartados que regresa la búsqueda y su similitud

El agente construye el índice solo la primera vez que busca. Este comando sirve para hacerlo
antes (con EMBEDDINGS=local descarga el modelo, unos 490 MB) y para comprobar que funciona.
"""

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description="Indexa el manual en ChromaDB y prueba una búsqueda.")
    ap.add_argument("--probar", help="pregunta de prueba")
    args = ap.parse_args()
    for archivo in (RAIZ / ".env", RAIZ.parent / ".env"):
        load_dotenv(archivo, override=False)   # GOOGLE_API_KEY, si EMBEDDINGS=gemini

    from gestion_pendientes import rag_core
    from gestion_pendientes.manual import MANUAL, buscar_procedimiento, palabras

    col = rag_core.coleccion(MANUAL, palabras)
    print(f"Índice listo: {col.count()} apartados, embeddings '{rag_core.tipo_de_embeddings()}', "
          f"similitud mínima {rag_core.similitud_minima()}.")
    if args.probar:
        print("Similitud de cada apartado:", rag_core.cercanos(args.probar, MANUAL, palabras, col.count()))
        print(json.dumps(buscar_procedimiento(args.probar), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
