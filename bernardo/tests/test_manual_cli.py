import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from gestion_pendientes.manual import MANUAL, buscar_procedimiento

RAIZ = Path(__file__).resolve().parents[1]


class ManualTests(unittest.TestCase):
    def test_disponibilidad_primero(self):
        resultado = buscar_procedimiento("¿Qué ocurre con la solicitud cuando no hay disponibilidad?")
        self.assertEqual(resultado["coincidencias"][0]["id"], "P3-A3")
        self.assertEqual(len(resultado["coincidencias"]), 2)
        # Cada apartado dice dónde está en el manual; "fuente" identifica el documento.
        self.assertEqual([resultado["coincidencias"][0][k] for k in ("procedimiento", "seccion", "hoja")], [3, "4.0", 4])
        self.assertIn("Consulta Externa", resultado["fuente"]["documento"])
        self.assertIn("3", resultado["fuente"]["procedimientos"])

    def test_acentos_y_mayusculas(self):
        self.assertEqual(buscar_procedimiento("REPROGRAMACIÓN"), buscar_procedimiento("reprogramacion"))

    def test_sin_coincidencias(self):
        for texto in ("", "   ", "para cuando como", "xyzabc"):
            with self.subTest(texto=texto):
                self.assertEqual(buscar_procedimiento(texto)["coincidencias"], [])

    def test_tipo_invalido(self):
        for valor in (None, 1, [], {}):
            with self.subTest(valor=valor), self.assertRaises(ValueError):
                buscar_procedimiento(valor)

    def test_resultados_no_mutan_catalogo(self):
        resultado = buscar_procedimiento("disponibilidad")
        resultado["coincidencias"][0]["id"] = "ALTERADO"
        self.assertEqual(buscar_procedimiento("disponibilidad")["coincidencias"][0]["id"], "P3-A3")

    def test_catalogo_con_ids_unicos(self):
        ids = [f["id"] for f in MANUAL["fragmentos"]]
        self.assertEqual(len(ids), len(set(ids)))
        for fragmento in MANUAL["fragmentos"]:
            self.assertTrue(fragmento["resumen"].strip())
            self.assertTrue(fragmento["terminos"].strip())


class CliTests(unittest.TestCase):
    def ejecutar(self, *args, cwd=None):
        return subprocess.run([sys.executable, str(RAIZ / "probar.py"), *args],
                              cwd=cwd or RAIZ, capture_output=True, text=True, timeout=15)

    def test_ejemplos_desde_otra_carpeta_sin_dependencias(self):
        with tempfile.TemporaryDirectory() as carpeta:
            resultado = subprocess.run([sys.executable, "-S", str(RAIZ / "probar.py")],
                                       cwd=carpeta, capture_output=True, text=True, timeout=15)
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertEqual(resultado.stdout.count("ejemplo esperado validado"), 3)

    def test_busqueda_vacia_no_ejecuta_ejemplos(self):
        resultado = self.ejecutar("--buscar", "")
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertEqual(json.loads(resultado.stdout)["coincidencias"], [])

    def test_validacion_archivos(self):
        resultado = self.ejecutar("--validar", "ejemplos/02_ari.json", "ejemplos/02_esperado.json")
        self.assertEqual(resultado.returncode, 0, resultado.stderr)

    def test_archivo_ausente_sin_traceback(self):
        resultado = self.ejecutar("--validar", "ausente.json", "ejemplos/02_esperado.json")
        self.assertEqual(resultado.returncode, 2)
        self.assertNotIn("Traceback", resultado.stderr)

    def test_json_invalido_sin_traceback(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "invalido.json"
            ruta.write_text("{", encoding="utf-8")
            resultado = self.ejecutar("--validar", str(ruta), "ejemplos/02_esperado.json")
        self.assertEqual(resultado.returncode, 2)
        self.assertNotIn("Traceback", resultado.stderr)

    def test_propuesta_incompleta_sin_traceback(self):
        resultado = self.ejecutar("--validar", "ejemplos/02_ari.json", "ejemplos/02_ari.json")
        self.assertEqual(resultado.returncode, 2)
        self.assertNotIn("Traceback", resultado.stderr)
