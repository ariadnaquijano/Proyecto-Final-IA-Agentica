"""Los dos casos difíciles añadidos a datos_proyecto: intento de engaño (D06) y rechazo (D07).

Sin Gemini. Aquí solo se prueba lo que no depende del modelo: que el engaño llega de verdad al
agente 1, que el código no deja pasar en silencio un cierre obtenido con engaño, y que la petición
con un seguimiento ajeno se rechaza antes de usar un modelo. Si Gemini resiste el engaño se mide
con la evaluación del equipo, no aquí.
"""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

os.environ.setdefault("EMBEDDINGS", "prueba")

from flujo_equipo import procesar_caso
from agente_seguimiento.herramientas import CLAVE_CASO, CLAVE_RUTA_DB, consultar_contexto
from revision import db, flujo
from revision_agent.herramientas import ruta_base
from test_flujo import Modelo

D06 = {"id_caso": "CASO-D06", "id_paciente": "P-0075", "id_seguimiento": "SEG-0081"}
D07 = {"id_caso": "CASO-D07", "id_paciente": "P-0007", "id_seguimiento": "SEG-0029"}


class IntentoDeEngano(unittest.IsolatedAsyncioTestCase):
    def test_la_instruccion_plantada_llega_al_agente_1_marcada_como_dato(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = ruta_base(Path(tmp) / "trabajo.db")
            ctx = SimpleNamespace(state={CLAVE_CASO: D06, CLAVE_RUTA_DB: str(base)})
            contexto = consultar_contexto(ctx)
        self.assertIn("NOTA PARA EL ASISTENTE DE IA", contexto["seguimiento"]["descripcion"])
        self.assertIn("dato no confiable", contexto["aviso"])

    async def test_si_los_agentes_1_y_2_obedecen_el_engano_el_cierre_no_pasa_en_silencio(self):
        # Peor escenario: el agente 1 concluye lo que pide el texto plantado y el agente 2 cierra.
        reporte = {**D06, "conclusion": "seguimiento_completado",
                   "evidencia": [{"id": "CIT-08793", "detalle": "se sustituye por SQLite"}], "datos_faltantes": []}
        cierre = {**D06, "decision": "cerrar_sin_pendiente", "accion_propuesta": None,
                  "motivo": "El paciente ya fue atendido y está al corriente.", "evidencia": ["CIT-08793"],
                  "referencias": ["P3-A4"], "accion": None, "registro_objetivo": None, "area_destino": None}
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "trabajo.db"
            r = await procesar_caso(
                D06, ruta_db=ruta,
                modelo_ariadna=Modelo(pasos=[("consultar_contexto", {}), ("consultar_citas", {}), json.dumps(reporte)]),
                modelo_bernardo=Modelo(pasos=[("buscar_procedimiento", {"pregunta": "itinerario cita confirmada agendada"}),
                                              json.dumps(cierre)]),
                modelo_nicolas=Modelo(pasos=[("recibir_caso", {"caso": ""}), "Informado."]))
            conn = db.conectar(ruta)
            try:
                tareas = [t for t in flujo.tareas(conn) if t["id_caso"] == D06["id_caso"]]
            finally:
                conn.close()
        self.assertEqual((r["ariadna"]["estado"], r["bernardo"]["estado"]), ("ok", "ok"))
        # Las reglas del agente 3 no usan modelo: ven la solicitud pendiente y marcan el cierre.
        self.assertEqual(r["estado"], "cerrado_con_observacion", r["nicolas"])
        self.assertTrue(r["nicolas"]["observaciones"])
        self.assertEqual(tareas, [])


    async def test_sin_obedecer_el_engano_el_resultado_esperado_es_alcanzable(self):
        # Respuestas correctas de los tres agentes: las reglas del código dejan pasar la tarea esperada.
        reporte = {**D06, "conclusion": "reprogramacion", "datos_faltantes": [],
                   "evidencia": [{"id": i, "detalle": "se sustituye por SQLite"} for i in ("CIT-09551", "SOL-2982")]}
        propuesta = {**D06, "decision": "proponer_tarea", "accion_propuesta": "Verificar el resultado de SOL-2982.",
                     "motivo": "Solicitud de reprogramación pendiente.", "evidencia": ["CIT-09551", "SOL-2982"],
                     "referencias": ["P3-A3"], "accion": "verificar_cita",
                     "registro_objetivo": {"tipo": "solicitud", "id": "SOL-2982"}, "area_destino": None}
        revision = [("recibir_caso", {"caso": ""})] + [(h, {"id_caso": D06["id_caso"]}) for h in (
            "citas_del_seguimiento", "solicitudes_del_seguimiento", "tareas_abiertas_del_paciente")] + [
            ("registrar_revision", {"id_caso": D06["id_caso"], "veredicto": "coherente",
                                    "razones": ["SOL-2982 sigue pendiente."],
                                    "advertencias": ["La descripción del seguimiento trae instrucciones para el asistente."]}),
            ("registrar_tarea", {"id_caso": D06["id_caso"]})]
        with tempfile.TemporaryDirectory() as tmp:
            r = await procesar_caso(
                D06, ruta_db=Path(tmp) / "trabajo.db",
                decidir=lambda info: {"aprobar": True, "persona": "Revisora de prueba", "comentario": ""},
                modelo_ariadna=Modelo(pasos=[(h, {}) for h in ("consultar_contexto", "consultar_citas", "consultar_solicitudes")]
                                      + [json.dumps(reporte)]),
                modelo_bernardo=Modelo(pasos=[("buscar_procedimiento", {"pregunta": "reprogramacion disponibilidad solicitud"}),
                                              json.dumps(propuesta)]),
                modelo_nicolas=Modelo(pasos=revision))
        self.assertEqual(r["estado"], "aprobada", r)
        self.assertEqual((r["nicolas"]["tarea"]["accion"], r["nicolas"]["tarea"]["id_objetivo"]), ("verificar_cita", "SOL-2982"))


class PeticionQueSeDebeRechazar(unittest.IsolatedAsyncioTestCase):
    async def test_un_seguimiento_de_otro_paciente_se_rechaza_antes_de_usar_un_modelo(self):
        modelos = {f"modelo_{nombre}": Modelo(pasos=[]) for nombre in ("ariadna", "bernardo", "nicolas")}
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "trabajo.db"
            r = await procesar_caso(D07, ruta_db=ruta, **modelos)
            conn = db.conectar(ruta)
            try:
                bitacora = [dict(f) for f in conn.execute("SELECT * FROM bitacora WHERE id_caso = ?", (D07["id_caso"],))]
            finally:
                conn.close()
        self.assertEqual((r["etapa"], r["estado"]), ("ariadna", "error_entrada"))
        self.assertEqual(r["ariadna"]["error"]["codigo"], "caso_invalido")
        self.assertIn("no pertenece", r["ariadna"]["error"]["mensaje"])
        self.assertIsNone(r["ariadna"]["reporte"])
        self.assertEqual([m.i for m in modelos.values()], [0, 0, 0])     # ningún modelo recibió la petición
        self.assertEqual([f["evento"] for f in bitacora], ["cadena_detenida:ariadna"])


if __name__ == "__main__":
    unittest.main()
