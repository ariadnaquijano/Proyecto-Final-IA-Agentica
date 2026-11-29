from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import unittest

from jsonschema import Draft202012Validator

from agente_seguimiento.datos import (
    ErrorDatos,
    RepositorioSeguimiento,
    conectar_solo_lectura,
)
from agente_seguimiento.validacion import validar_y_normalizar_reporte


RAIZ = Path(__file__).resolve().parents[2]


class DatosRealesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = RepositorioSeguimiento()

    def test_fecha_corte_y_base_solo_lectura(self):
        self.assertEqual(self.repo.fecha_corte(), "2026-11-20")
        with conectar_solo_lectura(self.repo.ruta_db) as conn:
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("DELETE FROM citas")

    def test_reprogramacion_confirmada(self):
        citas = {c["id_cita"]: c for c in self.repo.citas_del_seguimiento("P-0008", "SEG-0009")}
        solicitudes = {
            s["id_solicitud"]: s
            for s in self.repo.solicitudes_del_seguimiento("P-0008", "SEG-0009")
        }
        self.assertEqual(citas["CIT-09572"]["estado"], "cancelada")
        self.assertEqual(solicitudes["SOL-2971"]["estado"], "atendida")
        self.assertEqual(solicitudes["SOL-2971"]["id_cita_asignada"], "CIT-09659")
        self.assertEqual(citas["CIT-09659"]["estado"], "confirmada")

    def test_solicitud_pendiente(self):
        solicitudes = {
            s["id_solicitud"]: s
            for s in self.repo.solicitudes_del_seguimiento("P-0004", "SEG-0004")
        }
        self.assertEqual(solicitudes["SOL-2955"]["estado"], "pendiente")
        self.assertIsNone(solicitudes["SOL-2955"]["id_cita_asignada"])

    def test_inasistencia_sin_evidencia_posterior(self):
        citas = self.repo.citas_del_seguimiento("P-0006", "SEG-0007")
        clave = next(c for c in citas if c["id_cita"] == "CIT-08868")
        posteriores = [c for c in citas if c["fecha"] > clave["fecha"]]
        self.assertEqual(clave["estado"], "no_asistida")
        self.assertEqual(posteriores, [])

    def test_otro_servicio_no_pertenece_al_seguimiento(self):
        citas = {
            c["id_cita"]: c
            for c in self.repo.citas_del_paciente_desde("P-0028", "SEG-0031", "2026-07-01")
        }
        self.assertTrue(citas["CIT-09035"]["pertenece_seguimiento_objetivo"])
        self.assertFalse(citas["CIT-09454"]["pertenece_seguimiento_objetivo"])
        self.assertFalse(citas["CIT-09725"]["pertenece_seguimiento_objetivo"])

    def test_contradiccion_cita_antecedente(self):
        citas = {c["id_cita"]: c for c in self.repo.citas_del_seguimiento("P-0014", "SEG-0016")}
        antecedentes, _ = self.repo.antecedentes_desde("P-0014", "SEG-0016", "2026-10-01")
        mismo_dia = [a for a in antecedentes if a["fecha"] == "2026-10-01" and a["mismo_servicio_objetivo"]]
        self.assertEqual(citas["CIT-09428"]["estado"], "no_asistida")
        self.assertEqual([a["id_antecedente"] for a in mismo_dia], ["ANT-44389"])

    def test_registro_de_otro_paciente_se_rechaza(self):
        with self.assertRaisesRegex(ErrorDatos, "otro paciente"):
            self.repo.registro_por_id("P-0008", "SEG-0009", "CIT-09820")

    def test_reporte_normalizado_cumple_schema_de_bernardo(self):
        cita = self.repo.registro_por_id("P-0008", "SEG-0009", "CIT-09572")
        solicitud = self.repo.registro_por_id("P-0008", "SEG-0009", "SOL-2971")
        consultados = {
            "CIT-09572": {"tipo": cita[0], "registro": cita[1]},
            "SOL-2971": {"tipo": solicitud[0], "registro": solicitud[1]},
        }
        caso = {"id_caso": "CASO-C04", "id_paciente": "P-0008", "id_seguimiento": "SEG-0009"}
        reporte = validar_y_normalizar_reporte(
            {**caso, "conclusion": "reprogramacion", "evidencia": [
                {"id": "CIT-09572", "detalle": "texto del modelo"},
                {"id": "SOL-2971", "detalle": "texto del modelo"},
            ], "datos_faltantes": []},
            caso,
            consultados,
        )
        esquema = json.loads(
            (RAIZ / "bernardo" / "contratos" / "v1" / "reporte.schema.json").read_text(encoding="utf-8")
        )
        Draft202012Validator.check_schema(esquema)
        Draft202012Validator(esquema).validate(reporte)
        self.assertIn("fecha=2026-11-02", reporte["evidencia"][0]["detalle"])


if __name__ == "__main__":
    unittest.main()
