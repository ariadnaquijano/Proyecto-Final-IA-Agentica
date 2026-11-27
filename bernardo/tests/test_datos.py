from collections import Counter
from copy import deepcopy
from datetime import date
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from generar_datos import FECHA_CORTE, generar, guardar, validar_datos

RAIZ = Path(__file__).resolve().parents[1]


class DatosTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.datos = generar()

    def test_cantidades_solicitadas(self):
        self.assertEqual(len(self.datos["pacientes"]), 500)
        self.assertEqual(len(self.datos["citas"]), 10000)
        self.assertEqual(len(self.datos["solicitudes"]), 3000)
        self.assertEqual(len(self.datos["seguimientos"]), 1000)

    def test_todos_los_pacientes_tienen_datos(self):
        pacientes = {p["id_paciente"] for p in self.datos["pacientes"]}
        for tabla, cantidad in (("citas", 20), ("solicitudes", 6), ("seguimientos", 2)):
            with self.subTest(tabla=tabla):
                conteo = Counter(f["id_paciente"] for f in self.datos[tabla])
                self.assertEqual(set(conteo), pacientes)
                self.assertEqual(set(conteo.values()), {cantidad})

    def test_relaciones_y_fechas_independientes(self):
        seguimientos = {s["id_seguimiento"]: s for s in self.datos["seguimientos"]}
        citas = {c["id_cita"]: c for c in self.datos["citas"]}
        for solicitud in self.datos["solicitudes"]:
            seguimiento = seguimientos[solicitud["id_seguimiento"]]
            self.assertEqual(solicitud["id_paciente"], seguimiento["id_paciente"])
            for campo in ("id_cita_origen", "id_cita_destino"):
                if solicitud[campo]:
                    cita = citas[solicitud[campo]]
                    self.assertEqual(cita["id_paciente"], solicitud["id_paciente"])
                    self.assertEqual(cita["id_seguimiento"], solicitud["id_seguimiento"])
        for cita in citas.values():
            self.assertLessEqual(date.fromisoformat(cita["fecha_registro"]), FECHA_CORTE)
            if cita["estado"] == "programada":
                self.assertGreater(date.fromisoformat(cita["fecha_cita"]), FECHA_CORTE)
            if cita["estado"] in {"atendida", "no_asistio"}:
                self.assertLessEqual(date.fromisoformat(cita["fecha_cita"]), FECHA_CORTE)

    def test_diversidad_de_estados(self):
        self.assertEqual({c["estado"] for c in self.datos["citas"]},
                         {"atendida", "programada", "no_asistio", "cancelada"})
        self.assertEqual({s["estado"] for s in self.datos["solicitudes"]},
                         {"resuelta", "cita_asignada", "pendiente", "en_espera", "cancelada"})

    def test_otro_seguimiento_no_resuelve_solicitud(self):
        citas = {c["id_cita"]: c for c in self.datos["citas"]}
        por_paciente = {}
        for cita in citas.values():
            por_paciente.setdefault(cita["id_paciente"], []).append(cita)
        casos = 0
        for solicitud in self.datos["solicitudes"]:
            if solicitud["estado"] != "pendiente":
                continue
            origen = citas[solicitud["id_cita_origen"]]
            atenciones = [c for c in por_paciente[solicitud["id_paciente"]]
                          if c["estado"] == "atendida" and c["fecha_cita"] > origen["fecha_cita"]
                          and c["especialidad"] != origen["especialidad"]]
            if atenciones:
                casos += 1
                self.assertIsNone(solicitud["id_cita_destino"])
                self.assertIsNone(solicitud["fecha_resolucion"])
                self.assertTrue(all(c["id_seguimiento"] != origen["id_seguimiento"] for c in atenciones))
        self.assertGreaterEqual(casos, 5)

    def test_reproducibilidad(self):
        self.assertEqual(self.datos, generar())

    def test_otra_semilla_y_fecha(self):
        datos = generar(semilla=42, fecha_corte=date(2025, 1, 1))
        validar_datos(datos, date(2025, 1, 1))
        self.assertNotEqual(datos["pacientes"], self.datos["pacientes"])

    def test_rechaza_ids_duplicados(self):
        datos = deepcopy(self.datos)
        datos["pacientes"][1]["id_paciente"] = datos["pacientes"][0]["id_paciente"]
        with self.assertRaisesRegex(ValueError, "duplicados"):
            validar_datos(datos)

    def test_rechaza_referencias_inexistentes(self):
        datos = deepcopy(self.datos)
        datos["solicitudes"][0]["id_cita_origen"] = "INEXISTENTE"
        with self.assertRaisesRegex(ValueError, "inexistente"):
            validar_datos(datos)

    def test_rechaza_paciente_incorrecto(self):
        datos = deepcopy(self.datos)
        datos["citas"][0]["id_paciente"] = datos["pacientes"][1]["id_paciente"]
        with self.assertRaisesRegex(ValueError, "no corresponden"):
            validar_datos(datos)

    def test_rechaza_atencion_futura(self):
        datos = deepcopy(self.datos)
        cita = next(c for c in datos["citas"] if c["estado"] == "atendida")
        cita["fecha_cita"] = "2099-01-01"
        with self.assertRaises(ValueError):
            validar_datos(datos)

    def test_rechaza_solicitud_abierta_con_destino(self):
        datos = deepcopy(self.datos)
        solicitud = next(s for s in datos["solicitudes"] if s["estado"] == "pendiente")
        solicitud["id_cita_destino"] = datos["citas"][0]["id_cita"]
        with self.assertRaisesRegex(ValueError, "abierta"):
            validar_datos(datos)

    def test_guardado_sin_sobrescritura(self):
        with tempfile.TemporaryDirectory() as carpeta:
            manifiesto = guardar(self.datos, carpeta)
            ruta = Path(carpeta) / "pacientes.json"
            contenido = ruta.read_bytes()
            self.assertEqual(hashlib.sha256(contenido).hexdigest(), manifiesto["sha256"][ruta.name])
            with self.assertRaisesRegex(ValueError, "Ya existen"):
                guardar(self.datos, carpeta)
            self.assertEqual(contenido, ruta.read_bytes())

    def test_archivos_entregados_coinciden_con_generador(self):
        for tabla in self.datos:
            with self.subTest(tabla=tabla):
                ruta = RAIZ / "datos_sinteticos" / f"{tabla}.json"
                self.assertEqual(json.loads(ruta.read_text(encoding="utf-8")), self.datos[tabla])

    def test_cli_valida_archivos_entregados_sin_dependencias(self):
        with tempfile.TemporaryDirectory() as carpeta:
            resultado = subprocess.run(
                [sys.executable, "-S", str(RAIZ / "generar_datos.py"), "--validar"],
                cwd=carpeta, capture_output=True, text=True, timeout=15,
            )
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn("Datos válidos", resultado.stdout)
