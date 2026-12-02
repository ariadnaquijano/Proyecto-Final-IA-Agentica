"""Medición por ejecución (modelo, tokens, latencia) y estructura de las instrucciones."""

import json
from pathlib import Path
import unittest

from google.adk.models.google_llm import Gemini
from google.genai import types
from jsonschema import Draft202012Validator

from evaluar_agente import ModeloContrato
from gestion_pendientes.agent import MODELO_POR_DEFECTO, crear_agente, nombre_del_modelo
from gestion_pendientes.evaluacion import cargar_casos
from gestion_pendientes.servicio import procesar_reporte

RAIZ = Path(__file__).resolve().parents[1]


class ModeloConUso(ModeloContrato):
    """Como ModeloContrato, pero informa consumo de tokens igual que Gemini."""
    model: str = "simulacion_con_uso"

    async def generate_content_async(self, llm_request, stream=False):
        async for respuesta in super().generate_content_async(llm_request, stream):
            yield respuesta.model_copy(update={"usage_metadata": types.GenerateContentResponseUsageMetadata(
                prompt_token_count=100, candidates_token_count=20, thoughts_token_count=5)})


def esquema(version):
    return Draft202012Validator(json.loads((RAIZ / "contratos" / version / "resultado.schema.json").read_text(encoding="utf-8")))


class MedicionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.caso = cargar_casos()[1]

    def modelo(self, clase, propuesta=None):
        return clase(consulta=self.caso["consulta_prueba"], propuesta=propuesta or self.caso["respuesta_referencia"])

    async def test_tokens_latencia_y_modelo_en_la_auditoria(self):
        resultado = await procesar_reporte(self.caso["reporte"], modelo=self.modelo(ModeloConUso))
        auditoria = resultado["auditoria"]
        self.assertEqual(resultado["estado"], "ok")
        self.assertEqual((auditoria["modelo"], auditoria["llamadas_al_modelo"]), ("simulacion_con_uso", 2))
        self.assertEqual((auditoria["tokens_entrada"], auditoria["tokens_salida"]), (200, 50))
        self.assertIsInstance(auditoria["latencia_ms"], int)
        self.assertEqual(list(esquema("v1").iter_errors(resultado)), [])

    async def test_sin_datos_de_uso_los_tokens_quedan_vacios(self):
        resultado = await procesar_reporte(self.caso["reporte"], modelo=self.modelo(ModeloContrato))
        auditoria = resultado["auditoria"]
        self.assertEqual((auditoria["llamadas_al_modelo"], auditoria["tokens_entrada"], auditoria["tokens_salida"]),
                         (0, None, None))
        self.assertEqual(list(esquema("v1").iter_errors(resultado)), [])

    async def test_la_traza_dice_como_se_busco_en_el_manual(self):
        # El caso propone verificar una solicitud; en v2 se nombra la acción y el seguimiento investigado.
        propuesta = dict(self.caso["respuesta_referencia"], accion="verificar_cita", area_destino=None,
                         registro_objetivo={"tipo": "seguimiento", "id": self.caso["reporte"]["id_seguimiento"]})
        resultado = await procesar_reporte(self.caso["reporte"], modelo=self.modelo(ModeloConUso, propuesta), estructurada=True)
        self.assertEqual(resultado["estado"], "ok", resultado["error"])
        busqueda = resultado["auditoria"]["consultas"][0]["busqueda"]
        self.assertIn(busqueda["modo"], ("hibrida", "terminos"))
        if busqueda["modo"] == "terminos":     # sin chromadb instalado, la traza dice por qué
            self.assertIn("no disponible", busqueda["motivo"])
        self.assertEqual(list(esquema("v2").iter_errors(resultado)), [])


class ConfiguracionDelAgenteTests(unittest.TestCase):
    def test_modelo_con_reintentos_y_temperatura_cero(self):
        agente = crear_agente("modelo-prueba")
        self.assertIsInstance(agente.model, Gemini)
        self.assertEqual(agente.model.model, "modelo-prueba")
        self.assertEqual(agente.model.retry_options.attempts, 4)
        self.assertEqual(agente.model.retry_options.http_status_codes, [429, 503])
        self.assertEqual(agente.generate_content_config.temperature, 0)
        self.assertEqual(nombre_del_modelo("  "), MODELO_POR_DEFECTO)

    def test_instrucciones_con_la_estructura_de_clase(self):
        base, integrada = crear_agente().instruction, crear_agente(estructurada=True).instruction
        secciones = ["## ROL Y ALCANCE", "## HERRAMIENTAS", "## LÍMITES Y DECISIÓN", "## FORMATO DE SALIDA", "## PRIORIDAD"]
        posiciones = [base.index(seccion) for seccion in secciones]
        self.assertEqual(posiciones, sorted(posiciones))
        self.assertNotIn("CONTRATO DE INTEGRACIÓN V2", base)
        self.assertTrue(integrada.startswith(base))
        for accion in ("verificar_cita", "solicitar_informacion", "canalizar_personal"):
            self.assertIn(accion, integrada)
        # La instrucción dice qué respalda hoy el catálogo, y lo toma de manual.json.
        self.assertIn("Acciones con respaldo en el catálogo actual: verificar_cita (P3-A3); "
                      "solicitar_informacion (P4-A2, P5-A3); canalizar_personal (P3-POL9).", integrada)
        self.assertNotIn("Sin respaldo todavía", integrada)
        self.assertIn('{"tipo":"cita"|"solicitud"|"seguimiento", "id":"..."}', integrada)
        self.assertNotIn("{respaldo}", integrada)


if __name__ == "__main__":
    unittest.main()
