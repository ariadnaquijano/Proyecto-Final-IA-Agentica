from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from google.genai.errors import ClientError

from agente_seguimiento.servicio import _error_seguro


class ErrorSeguroTests(unittest.TestCase):
    def test_api_error_conserva_solo_metadatos_seguros(self):
        error = ClientError(
            404,
            {
                "error": {
                    "status": "NOT_FOUND",
                    "message": "GOOGLE_API_KEY=secreto paciente P-0001",
                }
            },
        )

        resultado = _error_seguro(error)

        self.assertEqual(resultado["codigo"], "error_ejecucion")
        self.assertEqual(resultado["tipo"], "ClientError")
        self.assertEqual(resultado["http_status"], 404)
        self.assertEqual(resultado["estado_api"], "NOT_FOUND")
        serializado = json.dumps(resultado)
        self.assertNotIn("secreto", serializado)
        self.assertNotIn("P-0001", serializado)

    def test_api_error_omite_estado_fuera_de_lista_segura(self):
        error = ClientError(
            403,
            {"error": {"status": "ESTADO_INTERNO_SENSIBLE", "message": "detalle privado"}},
        )

        resultado = _error_seguro(error)

        self.assertEqual(resultado["http_status"], 403)
        self.assertNotIn("estado_api", resultado)
        self.assertNotIn("detalle privado", json.dumps(resultado))

    def test_otros_errores_conservan_el_comportamiento_anterior(self):
        resultado = _error_seguro(ValueError("entrada invalida"))

        self.assertEqual(
            resultado,
            {"codigo": "error_datos", "mensaje": "entrada invalida", "tipo": "ValueError"},
        )


class ConfiguracionModeloTests(unittest.TestCase):
    def test_cli_carga_modelo_env_antes_de_importar_root_agent(self):
        raiz = Path(__file__).resolve().parents[2]
        esperado = "modelo-prueba-configuracion"
        entorno = os.environ.copy()
        entorno.pop("MODELO_GEMINI", None)

        proceso = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "from unittest.mock import patch; "
                    "from dotenv import load_dotenv as cargar; "
                    "from io import StringIO; "
                    "parche = patch(\"dotenv.load_dotenv\", side_effect=lambda *a, **k: cargar(stream=StringIO(\"MODELO_GEMINI=modelo-prueba-configuracion\"), override=False)); "
                    "parche.start(); import ejecutar_agente1; parche.stop(); "
                    "from agente_seguimiento.agent import root_agent; "
                    "print(root_agent.model.model)"
                ),
            ],
            cwd=raiz,
            env=entorno,
            capture_output=True,
            text=True,
            check=True,
        )

        self.assertEqual(proceso.stdout.strip(), esperado)


if __name__ == "__main__":
    unittest.main()
