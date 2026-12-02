"""Las otras dos acciones de la propuesta recorren la cadena completa.

Sin Gemini: los tres agentes siguen un guion sobre CASO-C07 y CASO-C09 de datos_proyecto. Se prueba
el código, no el criterio del modelo: el agente 2 solo acepta canalizar_personal o
solicitar_informacion si cita el apartado del manual que la respalda, el agente 3 la recibe, y la
persona ve ese apartado y su alcance antes de aprobar.

    python -m unittest discover -s pruebas_equipo -v
"""
import json
import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("EMBEDDINGS", "prueba")

import jsonschema

from flujo_equipo import procesar_caso, RAIZ
from revision import db, flujo
from test_flujo import Modelo

C07 = {"id_caso": "CASO-C07", "id_paciente": "P-0006", "id_seguimiento": "SEG-0007"}
C09 = {"id_caso": "CASO-C09", "id_paciente": "P-0012", "id_seguimiento": "SEG-0014"}

CANALIZAR = {"decision": "proponer_tarea", "accion": "canalizar_personal", "area_destino": "Recepción",
             "registro_objetivo": {"tipo": "cita", "id": "CIT-08868"},
             "accion_propuesta": "Turnar el caso a Recepción para que revise si procede programar el regreso.",
             "motivo": "La cita CIT-08868 no fue asistida y no hay solicitud ni cita posterior.",
             "evidencia": ["CIT-08868"], "referencias": ["P3-POL9"]}
SOLICITAR = {"decision": "proponer_tarea", "accion": "solicitar_informacion", "area_destino": None,
             "registro_objetivo": {"tipo": "cita", "id": "CIT-09482"},
             "accion_propuesta": "Pedir a Recepción el registro de asistencia de la cita CIT-09482.",
             "motivo": "La cita CIT-09482 ya pasó y sigue confirmada: no consta si la persona asistió.",
             "evidencia": ["CIT-09482"], "referencias": ["P4-A2"]}


def guion(caso, conclusion, pregunta, propuesta, faltantes=()):
    """Modelos con guion para los tres agentes. El agente 3 revisa y pide la aprobación."""
    reporte = {**caso, "conclusion": conclusion, "datos_faltantes": list(faltantes),
               "evidencia": [{"id": i, "detalle": "se sustituye por SQLite"} for i in propuesta["evidencia"]]}
    revisar = [("recibir_caso", {"caso": ""})]
    revisar += [(h, {"id_caso": caso["id_caso"]}) for h in
                ("citas_del_seguimiento", "solicitudes_del_seguimiento", "tareas_abiertas_del_paciente")]
    revisar += [("registrar_revision", {"id_caso": caso["id_caso"], "veredicto": "coherente",
                                        "razones": ["Los registros respaldan la acción."], "advertencias": []}),
                ("registrar_tarea", {"id_caso": caso["id_caso"]})]
    return dict(
        modelo_ariadna=Modelo(pasos=[(h, {}) for h in ("consultar_contexto", "consultar_citas", "consultar_solicitudes")]
                              + [json.dumps(reporte)]),
        modelo_bernardo=Modelo(pasos=[("buscar_procedimiento", {"pregunta": pregunta}), json.dumps({**caso, **propuesta})]),
        modelo_nicolas=Modelo(pasos=revisar))


class OtrasAccionesTests(unittest.IsolatedAsyncioTestCase):
    async def correr(self, caso, modelos, aprobar=True):
        vistos = []
        def decidir(info):
            vistos.append(info["texto"])
            return {"aprobar": aprobar, "persona": "Revisora de prueba", "comentario": "Decisión de prueba"}
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "trabajo.db"
            r = await procesar_caso(caso, ruta_db=ruta, decidir=decidir, **modelos)
            conn = db.conectar(ruta)
            try:
                tareas = [t for t in flujo.tareas(conn) if t["id_caso"] == caso["id_caso"]]
            finally:
                conn.close()
        return r, tareas, vistos

    async def test_canalizar_personal_cita_la_politica_de_reingreso(self):
        r, tareas, vistos = await self.correr(C07, guion(
            C07, "posible_interrupcion", "posible interrupción: inasistencia sin solicitud ni cita posterior", CANALIZAR))
        self.assertEqual(r["estado"], "aprobada", r)
        esquema = json.loads((RAIZ / "bernardo/contratos/v2/resultado.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(r["bernardo"], esquema)
        self.assertIn("P3-POL9", r["bernardo"]["auditoria"]["referencias_recuperadas"])
        self.assertEqual([(t["accion"], t["tipo_objetivo"], t["id_objetivo"], t["area_destino"]) for t in tareas],
                         [("canalizar_personal", "cita", "CIT-08868", "Recepción")])
        # La persona ve qué apartado se citó y hasta dónde llega, tomado del catálogo y no del modelo.
        self.assertIn("canalizar a Recepción", vistos[0])
        self.assertIn("Apartado del manual que cita el agente 2: P3-POL9 (procedimiento 3, política 9, hoja 3)", vistos[0])
        self.assertIn("Alcance del apartado citado P3-POL9: El manual no dice quién busca", vistos[0])

    async def test_solicitar_informacion_cita_el_registro_de_asistencia(self):
        r, tareas, vistos = await self.correr(C09, guion(
            C09, "informacion_insuficiente", "cita pasada sin registro de asistencia", SOLICITAR,
            faltantes=["Resultado de la cita CIT-09482"]))
        self.assertEqual(r["estado"], "aprobada", r)
        self.assertEqual([(t["accion"], t["tipo_objetivo"], t["id_objetivo"], t["area_destino"]) for t in tareas],
                         [("solicitar_informacion", "cita", "CIT-09482", None)])
        self.assertIn("Apartado del manual que cita el agente 2: P4-A2 (procedimiento 4, actividad 2, hoja 4)", vistos[0])

    async def test_si_la_persona_rechaza_no_queda_tarea(self):
        r, tareas, _ = await self.correr(C07, guion(
            C07, "posible_interrupcion", "posible interrupción del seguimiento", CANALIZAR), aprobar=False)
        self.assertEqual((r["estado"], tareas), ("rechazada", []))

    async def test_sin_citar_el_apartado_que_la_respalda_la_cadena_se_detiene(self):
        # El agente 2 recupera la política de reingreso pero cita la recepción de solicitudes.
        modelos = guion(C07, "posible_interrupcion", "inasistencia sin solicitud ni cita posterior",
                        {**CANALIZAR, "referencias": ["P3-A1"]})
        r, tareas, vistos = await self.correr(C07, modelos)
        self.assertEqual((r["etapa"], r["estado"]), ("bernardo", "revision_tecnica"))
        self.assertIsNone(r["nicolas"])
        self.assertEqual((modelos["modelo_nicolas"].i, tareas, vistos), (0, [], []))


if __name__ == "__main__":
    unittest.main()
