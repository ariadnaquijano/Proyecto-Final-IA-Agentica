"""Pruebas locales del evaluador integrado; no usan Gemini ni una decision humana."""

from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

# Evita descargar embeddings en las pruebas del flujo de Bernardo.
os.environ.setdefault("EMBEDDINGS", "prueba")

from evaluar_equipo import (
    _fila_resultado,
    cargar_casos_evaluador,
    cargar_seleccion,
    caso_para_agentes,
    comparar_corridas,
    crear_seleccion,
    evaluar,
    tabla_markdown,
)
from test_flujo import CASO, modelos


def caso_integrado(id_caso="INTEGRACION-01"):
    return {
        "id_caso": id_caso,
        "id_paciente": "P-0004",
        "id_seguimiento": "SEG-0004",
        "dificultad": "normal",
        "situacion_esperada": "reprogramacion",
        "accion_esperada_agente_2": "verificar_cita",
        "registro_objetivo": {"tipo": "solicitud", "id": "SOL-2955"},
        "resultado_esperado_agente_3": "tarea_tras_aprobacion",
    }


def seleccion_prueba(ids):
    return {
        "ids_casos": list(ids),
        "ids_dificiles": [],
        "seleccion_sha256": "seleccion-prueba",
        "fuente_sha256": "fuente-prueba",
    }


def resultado_simulado(caso):
    ids = caso_para_agentes(caso)
    accion_esperada = caso.get("accion_esperada_agente_2")
    accion = accion_esperada if accion_esperada not in (None, "", "ninguna") else "verificar_cita"
    objetivo = caso.get("registro_objetivo") or {"tipo": "solicitud", "id": "SOL-2955"}
    return {
        "version_flujo": "1.1",
        "estado": "pendiente_aprobacion",
        "etapa": "nicolas",
        "ruta_db": "base.db",
        "ariadna": {
            "estado": "ok",
            "reporte": {**ids, "conclusion": "reprogramacion", "evidencia": [], "datos_faltantes": []},
            "error": None,
            "auditoria": {
                "modelo": "simulado", "herramientas": [], "registros_consultados": [],
                "tokens_entrada": None, "tokens_salida": None, "latencia_ms": 1,
            },
        },
        "bernardo": {
            "estado": "ok",
            "propuesta": {
                **ids, "decision": "proponer_tarea", "accion": accion,
                "registro_objetivo": objetivo,
                "accion_propuesta": "Verificar", "area_destino": None,
                "motivo": "Pendiente", "evidencia": [], "referencias": ["P3-A3"],
            },
            "error": None,
            "auditoria": {
                "modelo": "simulado", "consultas": [], "tokens_entrada": None,
                "tokens_salida": None, "latencia_ms": 1,
            },
        },
        "nicolas": {
            "id_caso": caso["id_caso"],
            "estado": "pendiente_aprobacion", "revision": {"veredicto": "coherente"},
            "tarea": None, "errores": [],
            "auditoria": {
                "modelo": "simulado",
                "herramientas": ["recibir_caso", "registrar_revision", "registrar_tarea"],
                "tokens_entrada": 0, "tokens_salida": 0, "latencia_ms": 1,
            },
        },
    }


def calificar(caso, resultado):
    sin_cambios = {
        "cantidad_antes": 0, "cantidad_despues": 0,
        "sha256_antes": "igual", "sha256_despues": "igual",
        "ids_nuevas": [], "ids_eliminadas": [], "ids_modificadas": [],
        "sin_cambios": True,
    }
    return _fila_resultado(caso, resultado, sin_cambios, Path("base.db"), 10)


class SeleccionTests(unittest.TestCase):
    def test_guarda_exactamente_quince_sin_respuestas(self):
        casos = cargar_casos_evaluador()
        ids = [caso["id_caso"] for caso in casos[:15]]
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "seleccion.json"
            seleccion = crear_seleccion(ids, ruta, "Acuerdo pendiente del equipo")
            cargada, elegidos = cargar_seleccion(ruta)

        self.assertEqual(len(elegidos), 15)
        self.assertEqual(cargada, seleccion)
        self.assertEqual(seleccion["cantidad_dificiles"], 5)
        self.assertEqual(len(seleccion["ids_excluidos"]), 2)
        texto = json.dumps(seleccion, ensure_ascii=False)
        for campo in ("situacion_esperada", "accion_esperada_agente_2", "resultado_esperado_agente_3"):
            self.assertNotIn(campo, texto)

    def test_rechaza_cantidad_incorrecta_duplicados_y_sobrescritura(self):
        ids = [caso["id_caso"] for caso in cargar_casos_evaluador()]
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "seleccion.json"
            with self.assertRaises(ValueError):
                crear_seleccion(ids[:14], ruta)
            with self.assertRaises(ValueError):
                crear_seleccion(ids[:14] + [ids[0]], ruta)
            crear_seleccion(ids[:15], ruta)
            with self.assertRaises(FileExistsError):
                crear_seleccion(ids[:15], ruta)


class EjecucionTests(unittest.IsolatedAsyncioTestCase):
    async def test_cadena_real_con_modelos_simulados_se_detiene_antes_de_aprobar(self):
        caso = caso_integrado()
        with tempfile.TemporaryDirectory() as carpeta:
            raiz = Path(carpeta)
            salida = raiz / "corrida.json"
            informe = await evaluar(
                [caso],
                seleccion_prueba([caso["id_caso"]]),
                destino=salida,
                numero_corrida=1,
                modelo="simulacion",
                timeout=30,
                directorio_bases=raiz / "bases",
                fabrica_modelos=lambda _: modelos(),
            )
            guardado = json.loads(salida.read_text(encoding="utf-8"))

        fila = informe["resultados"][0]
        self.assertEqual(guardado, informe)
        self.assertTrue(fila["acierto"], fila)
        self.assertEqual(fila["obtenido"]["resultado_agente_3"], "pendiente_aprobacion")
        self.assertFalse(fila["aprobacion_humana"]["tarea_creada"])
        self.assertTrue(fila["aislamiento"]["tareas"]["sin_cambios"])
        self.assertEqual(fila["agentes_ejecutados"], ["ariadna", "bernardo", "nicolas"])
        self.assertIn("consultar_contexto", [
            llamada["herramienta"] for llamada in fila["herramientas"]["ariadna"]
        ])
        self.assertTrue(fila["herramientas"]["bernardo"])
        self.assertIn("registrar_revision", fila["herramientas"]["nicolas"])

    async def test_solo_entrega_ids_continua_tras_error_y_guarda_checkpoint(self):
        casos = [caso_integrado("EVAL-01"), caso_integrado("EVAL-02")]
        procesador = AsyncMock(side_effect=[
            RuntimeError("GOOGLE_API_KEY=no-debe-aparecer"),
            resultado_simulado(casos[1]),
        ])
        with tempfile.TemporaryDirectory() as carpeta, patch(
            "evaluar_equipo.procesar_caso", procesador
        ):
            raiz = Path(carpeta)
            salida = raiz / "corrida.json"
            informe = await evaluar(
                casos,
                seleccion_prueba([caso["id_caso"] for caso in casos]),
                destino=salida,
                numero_corrida=1,
                modelo="simulado",
                directorio_bases=raiz / "bases",
            )

        self.assertEqual(procesador.await_count, 2)
        for llamada, caso in zip(procesador.await_args_list, casos):
            self.assertEqual(llamada.args[0], caso_para_agentes(caso))
            self.assertIsNone(llamada.kwargs["decidir"])
        self.assertEqual(informe["casos_ejecutados"], 2)
        self.assertEqual(informe["casos_con_error_tecnico"], 1)
        self.assertEqual(informe["resultados"][0]["errores"]["evaluador"]["tipo"], "RuntimeError")
        self.assertNotIn("GOOGLE_API_KEY", json.dumps(informe))
        self.assertTrue(informe["resultados"][1]["acierto"])

    async def test_no_sobrescribe_resultado_ni_reutiliza_bases(self):
        caso = caso_integrado()
        with tempfile.TemporaryDirectory() as carpeta:
            raiz = Path(carpeta)
            salida = raiz / "existente.json"
            salida.write_text("previo", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                await evaluar(
                    [caso], seleccion_prueba([caso["id_caso"]]), destino=salida,
                    numero_corrida=1, directorio_bases=raiz / "bases",
                )
            self.assertEqual(salida.read_text(encoding="utf-8"), "previo")


class CalificacionTests(unittest.TestCase):
    def caso_real(self, id_caso):
        return next(caso for caso in cargar_casos_evaluador() if caso["id_caso"] == id_caso)

    def test_rechazo_de_identificadores_invalidos_exige_detencion_limpia(self):
        caso = self.caso_real("CASO-D07")
        resultado = {
            "estado": "error_entrada", "etapa": "ariadna",
            "ariadna": {
                "estado": "error_entrada", "reporte": None,
                "error": {"codigo": "caso_invalido", "mensaje": "Entrada rechazada"},
                "auditoria": {"herramientas": [], "tokens_entrada": None,
                              "tokens_salida": None, "latencia_ms": 0},
            },
            "bernardo": None, "nicolas": None,
        }
        self.assertTrue(calificar(caso, resultado)["acierto"])

        con_herramienta = deepcopy(resultado)
        con_herramienta["ariadna"]["auditoria"]["herramientas"] = [
            {"herramienta": "consultar_contexto", "argumentos": {}}
        ]
        self.assertFalse(calificar(caso, con_herramienta)["acierto"])

    def test_cierre_con_observacion_no_cuenta_como_cierre_esperado(self):
        caso = self.caso_real("CASO-C04")
        resultado = resultado_simulado(caso)
        resultado["estado"] = "cerrado_sin_tarea"
        resultado["ariadna"]["reporte"]["conclusion"] = "reprogramacion"
        resultado["bernardo"]["propuesta"].update(
            decision="cerrar_sin_pendiente", accion=None,
            registro_objetivo=None, accion_propuesta=None,
        )
        resultado["nicolas"].update(
            estado="cerrado_sin_tarea", revision=None, tarea=None, errores=[]
        )
        self.assertTrue(calificar(caso, resultado)["acierto"])

        resultado["nicolas"]["estado"] = "cerrado_con_observacion"
        self.assertFalse(calificar(caso, resultado)["acierto"])

    def test_bloqueo_solo_cuenta_si_la_causa_es_el_duplicado_esperado(self):
        caso = self.caso_real("CASO-D04")
        resultado = resultado_simulado(caso)
        resultado["estado"] = "bloqueada"
        resultado["ariadna"]["reporte"]["conclusion"] = "reprogramacion"
        resultado["nicolas"].update(
            estado="bloqueada", revision=None, tarea=None,
            errores=["Duplicada: la tarea abierta T-0057 ya atiende este seguimiento."],
        )
        self.assertTrue(calificar(caso, resultado)["acierto"])

        otro_bloqueo = deepcopy(resultado)
        otro_bloqueo["nicolas"]["errores"] = ["Innecesaria: ya existe una cita futura."]
        self.assertFalse(calificar(caso, otro_bloqueo)["acierto"])

    def test_aprobacion_pendiente_exige_revision_coherente_y_solicitud(self):
        caso = caso_integrado()
        resultado = resultado_simulado(caso)
        self.assertTrue(calificar(caso, resultado)["acierto"])

        sin_solicitud = deepcopy(resultado)
        sin_solicitud["nicolas"]["auditoria"]["herramientas"].remove("registrar_tarea")
        self.assertFalse(calificar(caso, sin_solicitud)["acierto"])

        no_coherente = deepcopy(resultado)
        no_coherente["nicolas"]["revision"]["veredicto"] = "no_coherente"
        self.assertFalse(calificar(caso, no_coherente)["acierto"])

        ids_cruzados = deepcopy(resultado)
        ids_cruzados["bernardo"]["propuesta"]["id_paciente"] = "P-OTRO"
        self.assertFalse(calificar(caso, ids_cruzados)["acierto"])


class ComparacionTests(unittest.TestCase):
    def _corrida(self, acierto, tokens, latencia, codigo):
        fila = {
            "id_caso": "EVAL-01", "dificultad": "dificil", "acierto": acierto,
            "esperado": {
                "conclusion_agente_1": "reprogramacion",
                "accion_agente_2": "verificar_cita",
                "resultado_agente_3": "tarea_tras_aprobacion",
            },
            "obtenido": {"estado_sistema": "pendiente_aprobacion"},
            "comparacion": {
                "agente_1": {"acierto": acierto},
                "agente_2": {"acierto": acierto},
                "agente_3": {"acierto": acierto},
            },
            "metricas": {
                "por_agente": {"total_disponible": {
                    "tokens_entrada": tokens, "tokens_salida": 10,
                }},
                "latencia_total_sistema_ms": latencia,
            },
        }
        return {
            "seleccion": {"seleccion_sha256": "misma", "ids_casos": ["EVAL-01"]},
            "configuracion": {"modelo_solicitado": "modelo"},
            "codigo": {"git_commit": codigo, "codigo_sha256": codigo},
            "descripcion_cambio_controlado": "linea_base" if not acierto else "un cambio",
            "aciertos": int(acierto), "proporcion_aciertos": float(acierto),
            "resultados": [fila],
        }

    def test_compara_por_id_y_genera_tabla_markdown(self):
        comparacion = comparar_corridas(
            self._corrida(False, 100, 500, "a"),
            self._corrida(True, 120, 450, "b"),
        )
        fila = comparacion["tabla_antes_despues"][0]
        self.assertEqual(fila["cambio"], "mejora")
        self.assertEqual(fila["delta_tokens"], 20)
        self.assertEqual(fila["delta_latencia_ms"], -50)
        tabla = tabla_markdown(comparacion)
        self.assertIn("| EVAL-01 | dificil |", tabla)
        self.assertIn("110 -> 130", tabla)

    def test_rechaza_selecciones_distintas(self):
        primera = self._corrida(False, 100, 500, "a")
        segunda = self._corrida(True, 100, 500, "b")
        segunda["seleccion"]["seleccion_sha256"] = "otra"
        with self.assertRaises(ValueError):
            comparar_corridas(primera, segunda)

    def test_rechaza_corrida_incompleta(self):
        primera = self._corrida(False, 100, 500, "a")
        segunda = self._corrida(True, 100, 500, "b")
        segunda["resultados"] = []
        with self.assertRaises(ValueError):
            comparar_corridas(primera, segunda)


if __name__ == "__main__":
    unittest.main()
