"""Prueba la API de Gemini sin ADK, pacientes ni herramientas, y sin imprimir claves."""

import argparse
import asyncio
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types

from gestion_pendientes.errores import describir_error


async def probar_api(cliente, modelo, *, timeout=30):
    """Recibe el cliente asíncrono del SDK; facilita pruebas sin red."""
    etapas = []
    for nombre in ("consultar_modelo", "generar_texto_simple"):
        inicio = time.monotonic()
        try:
            if nombre == "consultar_modelo":
                await asyncio.wait_for(cliente.models.get(model=modelo), timeout=timeout)
                detalle = {"estado": "ok"}
            else:
                respuesta = await asyncio.wait_for(cliente.models.generate_content(
                    model=modelo,
                    contents="Responde solamente con la palabra OK.",
                    config=types.GenerateContentConfig(max_output_tokens=1024),
                ), timeout=timeout)
                # No imprime la respuesta del proveedor ni el contenido de los errores.
                texto = "".join(
                    p.text for c in (respuesta.candidates or [])
                    if c.content for p in (c.content.parts or []) if p.text and not p.thought
                )
                detalle = {"estado": "ok" if texto.strip() else "sin_texto",
                           "texto_recibido": bool(texto.strip()),
                           "respuesta_es_ok": texto.strip().rstrip(".! ").upper() == "OK"}
                if not texto.strip():
                    detalle["mensaje"] = "La API respondió sin texto visible; revisar finalización o límites de generación"
                    detalle["finalizaciones"] = [str(c.finish_reason.value) for c in (respuesta.candidates or []) if c.finish_reason]
        except Exception as exc:
            detalle = {"estado": "error", "error": describir_error(exc)}
        etapas.append({"etapa": nombre, "segundos": round(time.monotonic() - inicio, 2), **detalle})
        if detalle["estado"] != "ok":
            break
    return etapas


async def diagnosticar(*, modelo=None, timeout=30):
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("--timeout debe ser positivo y finito")
    elegido = modelo or os.getenv("MODELO_GEMINI", "").strip() or "gemini-3.5-flash-lite"
    clave = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    informe = {
        "modelo": elegido, "sdk_google_genai": version("google-genai"),
        "timeout_por_etapa_segundos": timeout, "intentos_por_peticion": 1,
        "clave_configurada": bool(clave), "etapas": [],
    }
    if os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").strip().lower() == "true":
        informe["error"] = {"codigo": "backend_no_admitido", "mensaje": "Este diagnóstico usa Gemini Developer API; no cambia la configuración de Vertex AI"}
        return informe
    if not clave:
        informe["error"] = {"codigo": "sin_clave", "mensaje": "Falta GOOGLE_API_KEY o GEMINI_API_KEY"}
        return informe
    try:
        async with genai.Client(
            vertexai=False, api_key=clave,
            http_options=types.HttpOptions(
                timeout=max(1, int(timeout * 1000)),
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        ).aio as cliente:
            informe["etapas"] = await probar_api(cliente, elegido, timeout=timeout)
    except Exception as exc:
        informe["error"] = describir_error(exc)
    return informe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modelo", help="Sobrescribe el modelo solo para esta prueba")
    parser.add_argument("--timeout", type=float, default=30, help="Segundos por etapa, sin reintentos automáticos")
    parser.add_argument("--salida", type=Path, help="Archivo JSON nuevo; también imprime el diagnóstico")
    args = parser.parse_args()
    if args.salida and args.salida.exists():
        parser.error("El archivo de salida ya existe; elige otro nombre")
    load_dotenv(Path(__file__).with_name(".env"), override=False)
    try:
        informe = asyncio.run(diagnosticar(modelo=args.modelo, timeout=args.timeout))
        contenido = json.dumps(informe, ensure_ascii=False, indent=2) + "\n"
        if args.salida:
            with args.salida.open("x", encoding="utf-8") as archivo:
                archivo.write(contenido)
        print(contenido, end="")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0 if not informe.get("error") and len(informe["etapas"]) == 2 and all(e["estado"] == "ok" for e in informe["etapas"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
