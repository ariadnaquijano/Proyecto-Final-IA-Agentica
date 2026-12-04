"""Inicia ADK con la configuración existente sin mostrar la clave."""

from pathlib import Path
import os
import sys

from dotenv import load_dotenv


RAIZ = Path(__file__).resolve().parents[2]
load_dotenv(RAIZ / "bernardo" / ".env", override=False)
if not (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")):
    raise SystemExit("No se encontró la clave de Gemini en el entorno o en bernardo/.env.")

from google.adk.cli import main  # noqa: E402

sys.argv = ["adk", "web", "--session_service_uri", "memory://"]
main()
