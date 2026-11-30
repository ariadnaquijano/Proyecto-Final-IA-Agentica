from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import evaluar_agente1 as modulo_evaluador
from evaluar_agente1 import (
    _agentes_esperados,
    _caso_para_agente,
    comparar_corridas,
    evaluar,
)


def _caso(id_caso: str, esperado: str = "reprogramacion") -> dict:
    return {
        "id_caso": id_caso,
        "id_paciente": f"P-{id_caso}",
        "id_seguimiento": f"SEG-{id_caso}",
        "dificultad": "normal",
        "situacion_esperada": esperado,
        "conclusion_esperada_agente_1": "texto narrativo existente",
        "accion_esperada_agente_2": "accion existente",
        "resultado_esperado_agente_3": "resultado existente",
    }


def _ejecucion(
    conclusion: str | None,
    *,
    estado: str = "ok",
    modelo: str = "gemini-3.5-flash-lite",
    tokens: int = 100,
) -> dict:
    reporte = None if conclusion is None else {
        "id_caso": "simulado",
        "conclusion": conclusion,
        "evidencia": [{"id": "CIT-001", "detalle": "evidencia simulada"}],
        "datos_faltantes": [],
    }
    return {
        "estado": estado,
        "reporte": reporte,
        "error": None if estado == "ok" else {
            "codigo": "error_ejecucion",
            "mensaje": "mensaje seguro",
            "tipo": "ServerError",
        },
        "auditoria": {
            "modelo": modelo,
            "fecha_corte": "2026-11-01",
            "herramientas": [
                {"herramienta": "consultar_contexto", "argumentos": {}},
                {"herramienta": "consultar_citas", "argumentos": {"desde": "2026-01-01"}},
            ],
            "registros_consultados": ["CIT-001"],
            "validacion_salida": "aceptada" if estado == "ok" else "pendiente",
            "tokens_entrada": tokens,
            "tokens_salida": 20,
            "latencia_ms": 500,
        },
    }


class EvaluadorTests(unittest.IsolatedAsyncioTestCase):
    async def test_continua_tras_error_y_guarda_checkpoint_completo(self):
        casos = [_caso("C01"), _caso("C02"), _caso("C03")]
        resultados = [
            _ejecucion("reprogramacion", tokens=100),
            _ejecucion(None, estado="error_ejecucion", tokens=0),
            _ejecucion("reprogramacion", tokens=300),
        ]
        investigar = AsyncMock(side_effect=resultados)
        with tempfile.TemporaryDirectory() as carpeta:
            destino = Path(carpeta) / "corrida.json"
            with patch("evaluar_agente1.investigar_caso", investigar), patch(
                "evaluar_agente1._actualizar_resultado",
                wraps=modulo_evaluador._actualizar_resultado,
            ) as actualizar:
                informe = await evaluar(
                    casos,
                    modelo="gemini-3.5-flash-lite",
                    timeout=30,
                    max_llm_calls=5,
                    destino=destino,
                )
            guardado = json.loads(destino.read_text(encoding="utf-8"))

        self.assertEqual(investigar.await_count, 3)
        self.assertEqual(actualizar.call_count, 3)
        self.assertEqual(investigar.await_args_list[0].kwargs["max_llm_calls"], 5)
        self.assertEqual(informe["casos_ejecutados"], 3)
        self.assertEqual(informe["casos_con_error"], 1)
        self.assertEqual(informe["aciertos"], 2)
        self.assertEqual(informe["proporcion_aciertos"], 0.6667)
        self.assertEqual(informe["modelo"], "gemini-3.5-flash-lite")
        self.assertEqual(informe["max_llm_calls"], 5)
        self.assertEqual(guardado, informe)
        primera = guardado["resultados"][0]
        self.assertEqual(primera["reporte"]["evidencia"][0]["id"], "CIT-001")
        self.assertEqual(primera["evidencia"][0]["id"], "CIT-001")
        self.assertEqual(primera["herramientas"][1]["argumentos"]["desde"], "2026-01-01")
        self.assertEqual(primera["registros_consultados"], ["CIT-001"])
        self.assertEqual(primera["tokens_entrada"], 100)
        self.assertEqual(primera["latencia_ms"], 500)

    async def test_excepcion_inesperada_no_detiene_ni_expone_mensaje(self):
        casos = [_caso("C01"), _caso("C02")]
        investigar = AsyncMock(
            side_effect=[RuntimeError("credencial secreta"), _ejecucion("reprogramacion")]
        )
        with patch("evaluar_agente1.investigar_caso", investigar):
            informe = await evaluar(casos, "modelo-prueba", 30, 4)

        self.assertEqual(investigar.await_count, 2)
        self.assertEqual(informe["resultados"][0]["error"]["tipo"], "RuntimeError")
        self.assertNotIn("credencial secreta", json.dumps(informe))
        self.assertTrue(informe["resultados"][1]["acierto"])

    async def test_no_sobrescribe_un_resultado_existente(self):
        with tempfile.TemporaryDirectory() as carpeta:
            destino = Path(carpeta) / "existente.json"
            destino.write_text("contenido previo", encoding="utf-8")
            investigar = AsyncMock()
            with patch("evaluar_agente1.investigar_caso", investigar):
                with self.assertRaises(FileExistsError):
                    await evaluar([_caso("C01")], "modelo-prueba", 30, destino=destino)
            self.assertEqual(destino.read_text(encoding="utf-8"), "contenido previo")
            investigar.assert_not_awaited()

    def test_entrada_sin_verdad_y_agentes_derivados_de_campos_existentes(self):
        caso = _caso("C01")

        self.assertEqual(
            _caso_para_agente(caso),
            {"id_caso": "C01", "id_paciente": "P-C01", "id_seguimiento": "SEG-C01"},
        )
        self.assertEqual(_agentes_esperados(caso), ["agente_1", "agente_2", "agente_3"])

    def test_compara_por_id_aunque_cambie_el_orden(self):
        corrida_1 = {
            "modelo": "modelo-a",
            "instrucciones_sha256": "hash-a",
            "casos_planeados": 2,
            "aciertos": 1,
            "proporcion_aciertos": 0.5,
            "tokens_entrada_total": 300,
            "latencia_promedio_ms": 600,
            "resultados": [
                {
                    "id_caso": "C02", "acierto": False, "obtenido": "x",
                    "estado": "ok", "tokens_entrada": 200, "latencia_ms": 700,
                },
                {
                    "id_caso": "C01", "acierto": True, "obtenido": "a",
                    "estado": "ok", "tokens_entrada": 100, "latencia_ms": 500,
                },
            ],
        }
        corrida_2 = {
            "modelo": "modelo-b",
            "instrucciones_sha256": "hash-b",
            "casos_planeados": 2,
            "aciertos": 2,
            "proporcion_aciertos": 1.0,
            "tokens_entrada_total": 350,
            "latencia_promedio_ms": 550,
            "resultados": [
                {
                    "id_caso": "C01", "acierto": True, "obtenido": "a",
                    "estado": "ok", "tokens_entrada": 110, "latencia_ms": 450,
                },
                {
                    "id_caso": "C02", "acierto": True, "obtenido": "b",
                    "estado": "ok", "tokens_entrada": 240, "latencia_ms": 650,
                },
            ],
        }

        comparacion = comparar_corridas(corrida_1, corrida_2)

        self.assertTrue(comparacion["mismos_casos"])
        self.assertEqual(comparacion["delta_proporcion_aciertos"], 0.5)
        self.assertEqual([fila["id_caso"] for fila in comparacion["resultados"]], ["C01", "C02"])
        self.assertEqual(comparacion["resultados"][1]["cambio"], "mejora")
        self.assertEqual(comparacion["resultados"][1]["delta_tokens_entrada"], 40)


if __name__ == "__main__":
    unittest.main()
