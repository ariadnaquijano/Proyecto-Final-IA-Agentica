"""Evalúa 15 casos: contratos con modelo simulado, o decisiones con Gemini real."""

import argparse
import asyncio
import json
import math
import os
from pathlib import Path
import sys

from dotenv import load_dotenv
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import Field

from gestion_pendientes.evaluacion import cargar_casos, comprobar_criterios, huella_reporte, recuperar_aciertos, version_agente
from gestion_pendientes.servicio import procesar_reporte


class ModeloContrato(BaseLlm):
    """Reproduce una respuesta escrita a mano; no razona ni mide calidad del LLM."""
    model: str = "simulacion_contrato"
    consulta: str
    propuesta: dict = Field(default_factory=dict)
    llamadas: int = 0

    async def generate_content_async(self, llm_request, stream=False):
        self.llamadas += 1
        if self.llamadas == 1:
            parte = types.Part(function_call=types.FunctionCall(
                name="buscar_procedimiento", args={"pregunta": self.consulta},
            ))
        elif self.llamadas == 2:
            if not any(p.function_response for c in llm_request.contents for p in (c.parts or [])):
                raise AssertionError("La herramienta no devolvió su resultado al modelo")
            parte = types.Part(text=json.dumps(self.propuesta, ensure_ascii=False))
        else:
            raise AssertionError("Ciclo adicional no previsto en la simulación")
        yield LlmResponse(content=types.Content(role="model", parts=[parte]))


async def evaluar(casos, *, modo="contratos", modelo=None, tiempo_limite=60, anterior=None, pausa=0, informar=None):
    if modo not in {"contratos", "real"}:
        raise ValueError("Modo de evaluación desconocido")
    if isinstance(pausa, bool) or not isinstance(pausa, (int, float)) or not math.isfinite(pausa) or pausa < 0:
        raise ValueError("La pausa debe ser un número finito mayor o igual a cero")
    if modo != "real" and (anterior is not None or pausa):
        raise ValueError("La reanudación y las pausas solo se usan en modo real")
    nombre_modelo = (modelo if isinstance(modelo, str) else getattr(modelo, "model", None)) or os.getenv("MODELO_GEMINI", "").strip() or "gemini-2.5-flash"
    if modo == "contratos":
        nombre_modelo = "simulacion_contrato"
    version = version_agente()
    por_id = recuperar_aciertos(casos, anterior, nombre_modelo) if anterior is not None else {}
    reutilizados = len(por_id)
    ejecutados = 0
    for caso in casos:
        if caso["id"] in por_id:
            continue
        if ejecutados and pausa:
            if informar:
                informar(f"Pausa de {pausa:g} segundos antes de {caso['id']}")
            await asyncio.sleep(pausa)
        motor = ModeloContrato(consulta=caso["consulta_prueba"], propuesta=caso["respuesta_referencia"]) if modo == "contratos" else modelo
        # En modo real el modelo solo recibe el reporte, nunca los criterios ni el esperado.
        resultado = await procesar_reporte(caso["reporte"], modelo=motor, tiempo_limite=tiempo_limite)
        fallos = comprobar_criterios(caso, resultado)
        ejecutados += 1
        por_id[caso["id"]] = {
            "id_caso": caso["id"], "dificil": caso["dificil"],
            "origen": "ejecucion_actual", "huella_reporte": huella_reporte(caso), "version_agente": version,
            "cumple_criterios_automaticos": not fallos, "fallos": fallos,
            "criterio_revision_humana": caso["criterios"]["revision_humana"],
            "resultado": resultado,
        }
        if informar:
            informar(f"{caso['id']}: {resultado['estado']}; {'cumple criterios' if not fallos else 'requiere revisión'}")
        if modo == "real" and resultado["estado"] == "error_ejecucion":
            # No repetir errores de red/credenciales en los otros catorce casos.
            break
    resultados = [por_id[c["id"]] for c in casos if c["id"] in por_id]
    advertencias = []
    if reutilizados:
        advertencias.append("Se conservan aciertos históricos revalidados; no es una ejecución nueva de todos los casos")
        if not anterior.get("modelo"):
            advertencias.append("El informe anterior no registró el modelo; no se pudo comprobar automáticamente su igualdad")
        if any(not r.get("huella_reporte") for r in resultados if r["origen"] == "informe_anterior"):
            advertencias.append("Hay resultados antiguos sin huella de entrada; solo se verificaron sus identificadores y criterios actuales")
    return {
        "modo": modo,
        "modelo": nombre_modelo, "version_agente": version, "pausa_entre_casos_segundos": pausa,
        "usa_modelo_real": modo == "real",
        "alcance": "Decisiones de Gemini con criterios automáticos; falta revisión semántica humana" if modo == "real" else "Solo contrato e integración local; respuestas escritas a mano",
        "casos_solicitados": len(casos), "casos_ejecutados": ejecutados,
        "casos_reutilizados": reutilizados,
        "casos_no_ejecutados": len(casos) - len(resultados),
        "casos_que_cumplen": sum(r["cumple_criterios_automaticos"] for r in resultados),
        "resultados": resultados,
        "advertencias": advertencias,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modo", choices=("contratos", "real"), default="contratos")
    parser.add_argument("--caso", help="Ejecutar solo un ID de caso, por ejemplo EVAL-001")
    parser.add_argument("--modelo", help="Modelo de Gemini; solo válido con --modo real")
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--reanudar", type=Path, help="Informe real anterior: conserva aciertos y ejecuta fallidos o pendientes")
    parser.add_argument("--pausa", type=float, default=0, help="Segundos entre casos en modo real; no evita cuotas diarias")
    parser.add_argument("--salida", type=Path, help="Archivo JSON nuevo para resultados y trazas")
    args = parser.parse_args()
    if args.modelo and args.modo != "real":
        parser.error("--modelo requiere --modo real")
    if args.reanudar and args.caso:
        parser.error("Usa --reanudar para la batería completa, o --caso para un caso aislado")
    if args.salida and args.salida.exists():
        parser.error("El archivo de salida ya existe; elige otro nombre")
    if args.modo == "real":
        load_dotenv(Path(__file__).with_name(".env"), override=False)
    try:
        casos = cargar_casos()
        if args.caso:
            casos = [caso for caso in casos if caso["id"] == args.caso]
            if not casos:
                raise ValueError("Caso desconocido")
        anterior = json.loads(args.reanudar.read_text(encoding="utf-8")) if args.reanudar else None
        informe = asyncio.run(evaluar(
            casos, modo=args.modo, modelo=args.modelo, tiempo_limite=args.timeout,
            anterior=anterior, pausa=args.pausa,
            informar=lambda mensaje: print(mensaje, file=sys.stderr, flush=True),
        ))
        if args.reanudar:
            informe["informe_anterior"] = str(args.reanudar)
        if args.salida:
            with args.salida.open("x", encoding="utf-8") as salida:
                json.dump(informe, salida, ensure_ascii=False, indent=2)
                salida.write("\n")
        resumen = {k: v for k, v in informe.items() if k != "resultados"}
        resumen["errores_ejecucion"] = [
            {"id_caso": r["id_caso"], **r["resultado"]["error"]}
            for r in informe["resultados"] if r["resultado"]["estado"] == "error_ejecucion"
        ]
        resumen["casos_fallidos"] = [
            {"id_caso": r["id_caso"], "estado": r["resultado"]["estado"],
             "fallos": r["fallos"], "error": r["resultado"]["error"]}
            for r in informe["resultados"] if not r["cumple_criterios_automaticos"]
        ]
        print(json.dumps(resumen, ensure_ascii=False, indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0 if informe["casos_que_cumplen"] == len(casos) else 1


if __name__ == "__main__":
    raise SystemExit(main())
