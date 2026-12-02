"""Pruebas locales, sin credenciales ni llamadas a Gemini."""

import os

# El índice vectorial del manual usa vectores deterministas: sin descargar modelos ni usar la API.
os.environ.setdefault("EMBEDDINGS", "prueba")
