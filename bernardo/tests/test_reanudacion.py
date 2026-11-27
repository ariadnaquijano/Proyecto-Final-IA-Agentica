from copy import deepcopy
import unittest
from unittest.mock import AsyncMock, patch

from evaluar_agente import evaluar
from gestion_pendientes.evaluacion import cargar_casos, comprobar_criterios, huella_reporte, recuperar_aciertos
from gestion_pendientes.manual import buscar_procedimiento


def resultado(caso):
    return {
        "version_contrato": "1.0", "id_ejecucion": caso["id"],
        "estado": "ok", "error": None, "propuesta": deepcopy(caso["respuesta_referencia"]),
        "auditoria": {
            "validacion_salida": "aceptada",
            "consultas": [{"pregunta": caso["consulta_prueba"], "referencias": caso["respuesta_referencia"]["referencias"], "fuente": {}}],
            "referencias_recuperadas": caso["respuesta_referencia"]["referencias"],
        },
    }


def informe_previo(casos):
    return {
        "modo": "real", "usa_modelo_real": True, "modelo": "modelo-prueba",
        "resultados": [{"id_caso": c["id"], "resultado": resultado(c),
                        "huella_reporte": huella_reporte(c), "cumple_criterios_automaticos": True}
                       for c in casos],
    }


class ReanudacionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.casos = cargar_casos()[:3]

    async def test_solo_ejecuta_fallidos_y_pendientes(self):
        anterior = informe_previo(self.casos[:2])
        anterior["resultados"][1]["resultado"]["estado"] = "error_ejecucion"
        anterior["resultados"][1]["resultado"]["propuesta"] = None
        copia = deepcopy(anterior)
        with patch("evaluar_agente.procesar_reporte", new=AsyncMock(side_effect=[resultado(c) for c in self.casos[1:]])) as procesar:
            nuevo = await evaluar(self.casos, modo="real", modelo="modelo-prueba", anterior=anterior)
        self.assertEqual(procesar.await_count, 2)
        self.assertEqual(procesar.call_args_list[0].args[0], self.casos[1]["reporte"])
        self.assertEqual(nuevo["casos_ejecutados"], 2)
        self.assertEqual(nuevo["casos_reutilizados"], 1)
        self.assertEqual(nuevo["casos_que_cumplen"], 3)
        self.assertEqual(nuevo["casos_no_ejecutados"], 0)
        self.assertEqual(nuevo["resultados"][0]["origen"], "informe_anterior")
        self.assertEqual(nuevo["resultados"][1]["origen"], "ejecucion_actual")
        self.assertEqual(anterior, copia)

    async def test_pausa_solo_entre_nuevas_ejecuciones(self):
        with patch("evaluar_agente.procesar_reporte", new=AsyncMock(side_effect=[resultado(c) for c in self.casos[1:]])), patch("evaluar_agente.asyncio.sleep", new=AsyncMock()) as dormir:
            await evaluar(self.casos, modo="real", modelo="modelo-prueba", anterior=informe_previo(self.casos[:1]), pausa=60)
        dormir.assert_awaited_once_with(60)

    async def test_429_detiene_sin_reintentos_de_casos(self):
        fallo = {"estado": "error_ejecucion", "propuesta": None, "error": {"http_status": 429}}
        with patch("evaluar_agente.procesar_reporte", new=AsyncMock(return_value=fallo)) as procesar, patch("evaluar_agente.asyncio.sleep", new=AsyncMock()) as dormir:
            nuevo = await evaluar(self.casos, modo="real", modelo="modelo-prueba", anterior=informe_previo(self.casos[:1]), pausa=60)
        self.assertEqual(procesar.await_count, 1)
        dormir.assert_not_awaited()
        self.assertEqual(nuevo["casos_ejecutados"], 1)
        self.assertEqual(nuevo["casos_reutilizados"], 1)
        self.assertEqual(nuevo["casos_no_ejecutados"], 1)

    async def test_informe_antiguo_declara_limitaciones(self):
        anterior = informe_previo(self.casos)
        del anterior["modelo"]
        for fila in anterior["resultados"]:
            del fila["huella_reporte"]
        with patch("evaluar_agente.procesar_reporte", new=AsyncMock()) as procesar:
            nuevo = await evaluar(self.casos, modo="real", modelo="modelo-prueba", anterior=anterior)
        procesar.assert_not_awaited()
        self.assertEqual(nuevo["casos_reutilizados"], 3)
        self.assertTrue(any("no registró el modelo" in a for a in nuevo["advertencias"]))
        self.assertTrue(any("sin huella" in a for a in nuevo["advertencias"]))
        self.assertNotIn("huella_reporte", nuevo["resultados"][0])

    async def test_pausa_invalida_no_consume_modelo(self):
        for pausa in (-1, float("nan"), float("inf"), True):
            with self.subTest(pausa=pausa), self.assertRaises(ValueError):
                await evaluar(self.casos, modo="real", pausa=pausa)

    def test_no_confia_en_bandera_de_acierto_previa(self):
        anterior = informe_previo(self.casos[:1])
        anterior["resultados"][0]["resultado"]["propuesta"]["id_paciente"] = "OTRO"
        self.assertEqual(recuperar_aciertos(self.casos, anterior, "modelo-prueba"), {})

    def test_no_reutiliza_un_reporte_modificado(self):
        anterior = informe_previo(self.casos[:1])
        casos = deepcopy(self.casos)
        casos[0]["reporte"]["evidencia"][0]["detalle"] = "Registro modificado"
        self.assertEqual(recuperar_aciertos(casos, anterior, "modelo-prueba"), {})

    def test_rechaza_otro_modelo_simulados_y_ids_duplicados(self):
        anterior = informe_previo(self.casos[:1])
        with self.assertRaises(ValueError):
            recuperar_aciertos(self.casos, anterior, "otro-modelo")
        simulado = dict(anterior, modo="contratos", usa_modelo_real=False)
        with self.assertRaises(ValueError):
            recuperar_aciertos(self.casos, simulado, "modelo-prueba")
        anterior["resultados"] *= 2
        with self.assertRaises(ValueError):
            recuperar_aciertos(self.casos, anterior, "modelo-prueba")


class RegresionCasosRealesTests(unittest.TestCase):
    def test_consulta_real_con_reprogramada_recupera_disponibilidad(self):
        for variante in ("reprogramada", "reprogramado", "reprogramadas", "reprogramados"):
            with self.subTest(variante=variante):
                recuperados = buscar_procedimiento(f"cita {variante} cancelada nueva solicitud seguimiento")
                self.assertEqual(recuperados["coincidencias"][0]["id"], "P3-A3")

    def test_revisar_es_valido_pero_recepcion_no_fundamenta_disponibilidad(self):
        caso = cargar_casos()[6]
        salida = resultado(caso)
        salida["propuesta"]["accion_propuesta"] = "Revisar el resultado de la nueva solicitud y si tiene cita asignada."
        self.assertEqual(comprobar_criterios(caso, salida), [])
        salida["propuesta"]["referencias"] = ["P3-A1"]
        salida["auditoria"]["referencias_recuperadas"] = ["P3-A1"]
        fallos = comprobar_criterios(caso, salida)
        self.assertIn("Falta fundamento requerido para este caso", fallos)
        self.assertNotIn("La acción no contiene ninguna operación administrativa esperada", fallos)

    def test_revision_humana_no_pasa_caso_de_verificacion(self):
        caso = cargar_casos()[2]
        salida = resultado(caso)
        salida["propuesta"].update(decision="revision_humana", accion_propuesta=None)
        self.assertEqual(comprobar_criterios(caso, salida), ["Decisión distinta de la esperada"])
