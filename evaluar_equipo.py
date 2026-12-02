"""Evaluador reproducible de la cadena Ariadna -> Bernardo -> Nicolas.

La verdad de evaluacion se lee solo en este proceso. A ``procesar_caso`` se le entregan
exclusivamente ``id_caso``, ``id_paciente`` e ``id_seguimiento``. El evaluador nunca toma una
decision humana: las propuestas de tarea deben quedar en ``pendiente_aprobacion``.
"""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import inspect
import json
import os
from pathlib import Path
import platform
import sqlite3
import statistics
import subprocess
import tempfile
import time
from typing import Callable
import zipfile

from dotenv import load_dotenv

import flujo_equipo
from flujo_equipo import procesar_caso
from revision_agent.herramientas import ruta_base


RAIZ = Path(__file__).resolve().parent
MIEMBRO_CASOS = "datos_proyecto/evaluacion/casos_prueba.json"
CAMPOS_ENTRADA = ("id_caso", "id_paciente", "id_seguimiento")
VERSION_EVALUADOR = "1.0"
ARCHIVOS_CODIGO = (
    "flujo_equipo.py",
    "agente_seguimiento/agent.py",
    "agente_seguimiento/instrucciones.py",
    "agente_seguimiento/herramientas.py",
    "agente_seguimiento/servicio.py",
    "bernardo/gestion_pendientes/agent.py",
    "bernardo/gestion_pendientes/controles.py",
    "bernardo/gestion_pendientes/manual.json",
    "bernardo/gestion_pendientes/manual.py",
    "bernardo/gestion_pendientes/servicio.py",
    "Agente 3 - Nicolas/revision/adaptador.py",
    "Agente 3 - Nicolas/revision/reglas.py",
    "Agente 3 - Nicolas/revision_agent/agent.py",
    "Agente 3 - Nicolas/revision_agent/herramientas.py",
    "Agente 3 - Nicolas/revision_agent/servicio.py",
)


def cargar_casos_evaluador() -> list[dict]:
    """Lee los 17 casos y sus respuestas; ninguna herramienta de agente llama esta funcion."""
    with zipfile.ZipFile(RAIZ / "datos_proyecto.zip") as paquete:
        casos = json.loads(paquete.read(MIEMBRO_CASOS).decode("utf-8"))
    if not isinstance(casos, list) or len(casos) != 17:
        raise ValueError("El paquete debe contener exactamente 17 casos disponibles")
    if len({caso.get("id_caso") for caso in casos if isinstance(caso, dict)}) != 17:
        raise ValueError("Los 17 casos deben tener identificadores unicos")
    return casos


def caso_para_agentes(caso: dict) -> dict:
    """Unica informacion del caso que recibe el sistema evaluado."""
    return {campo: caso[campo] for campo in CAMPOS_ENTRADA}


def _sha256_bytes(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def _sha256_archivo(ruta: Path) -> str:
    with ruta.open("rb") as archivo:
        digest = hashlib.sha256()
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            digest.update(bloque)
    return digest.hexdigest()


def _seleccion_sha256(ids: list[str], fuente_sha256: str) -> str:
    contenido = json.dumps(
        {"ids_casos": ids, "fuente_sha256": fuente_sha256},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return _sha256_bytes(contenido)


def _escribir_nuevo(destino: Path, contenido: dict | str) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    modo = "json" if isinstance(contenido, dict) else "texto"
    with destino.open("x", encoding="utf-8", newline="\n") as archivo:
        if modo == "json":
            json.dump(contenido, archivo, ensure_ascii=False, indent=2)
            archivo.write("\n")
        else:
            archivo.write(contenido)
            if contenido and not contenido.endswith("\n"):
                archivo.write("\n")


def _guardar_checkpoint(destino: Path, informe: dict) -> None:
    temporal: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destino.parent,
            prefix=f"{destino.name}.",
            suffix=".tmp",
            delete=False,
        ) as archivo:
            temporal = Path(archivo.name)
            json.dump(informe, archivo, ensure_ascii=False, indent=2)
            archivo.write("\n")
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(temporal, destino)
        temporal = None
    finally:
        if temporal is not None:
            temporal.unlink(missing_ok=True)


def crear_seleccion(ids: list[str], destino: Path, descripcion: str = "") -> dict:
    """Guarda una seleccion de 15 casos sin incluir respuestas esperadas."""
    casos = cargar_casos_evaluador()
    por_id = {caso["id_caso"]: caso for caso in casos}
    if len(ids) != 15 or len(set(ids)) != 15:
        raise ValueError("La seleccion debe contener exactamente 15 ids unicos")
    desconocidos = sorted(set(ids) - set(por_id))
    if desconocidos:
        raise ValueError(f"Casos desconocidos: {', '.join(desconocidos)}")

    orden = [caso["id_caso"] for caso in casos if caso["id_caso"] in set(ids)]
    dificiles = [id_caso for id_caso in orden if por_id[id_caso]["dificultad"] == "dificil"]
    if len(dificiles) < 5:
        raise ValueError("La seleccion debe contener al menos cinco casos dificiles")

    fuente_sha256 = _sha256_archivo(RAIZ / "datos_proyecto.zip")
    seleccion = {
        "version": "1.0",
        "creada_utc": datetime.now(timezone.utc).isoformat(),
        "descripcion": descripcion.strip(),
        "fuente": "datos_proyecto.zip::" + MIEMBRO_CASOS,
        "fuente_sha256": fuente_sha256,
        "seleccion_sha256": _seleccion_sha256(orden, fuente_sha256),
        "ids_casos": orden,
        "cantidad": len(orden),
        "ids_dificiles": dificiles,
        "cantidad_dificiles": len(dificiles),
        "ids_excluidos": [caso["id_caso"] for caso in casos if caso["id_caso"] not in set(orden)],
    }
    _escribir_nuevo(destino, seleccion)
    return seleccion


def cargar_seleccion(ruta: Path) -> tuple[dict, list[dict]]:
    seleccion = json.loads(ruta.read_text(encoding="utf-8"))
    if not isinstance(seleccion, dict) or seleccion.get("version") != "1.0":
        raise ValueError("El archivo de seleccion no tiene version 1.0")
    ids = seleccion.get("ids_casos")
    if not isinstance(ids, list) or len(ids) != 15 or len(set(ids)) != 15:
        raise ValueError("El archivo debe contener exactamente 15 ids unicos")

    casos = cargar_casos_evaluador()
    por_id = {caso["id_caso"]: caso for caso in casos}
    desconocidos = sorted(set(ids) - set(por_id))
    if desconocidos:
        raise ValueError(f"La seleccion contiene casos desconocidos: {', '.join(desconocidos)}")
    fuente_sha256 = _sha256_archivo(RAIZ / "datos_proyecto.zip")
    if seleccion.get("fuente_sha256") != fuente_sha256:
        raise ValueError("datos_proyecto.zip cambio despues de guardar la seleccion")
    if seleccion.get("seleccion_sha256") != _seleccion_sha256(ids, fuente_sha256):
        raise ValueError("La seleccion fue modificada o no coincide con su huella")
    elegidos = [por_id[id_caso] for id_caso in ids]
    dificiles = [caso["id_caso"] for caso in elegidos if caso["dificultad"] == "dificil"]
    if len(dificiles) < 5:
        raise ValueError("La seleccion ya no contiene cinco casos dificiles")
    if seleccion.get("cantidad") != 15 or seleccion.get("ids_dificiles") != dificiles:
        raise ValueError("Los metadatos de cantidad o dificultad de la seleccion no coinciden")
    return seleccion, elegidos


def _git(*argumentos: str) -> str | None:
    try:
        proceso = subprocess.run(
            ["git", *argumentos],
            cwd=RAIZ,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proceso.stdout.strip()


def _version_codigo() -> dict:
    huellas = {
        ruta: _sha256_archivo(RAIZ / ruta)
        for ruta in ARCHIVOS_CODIGO
        if (RAIZ / ruta).is_file()
    }
    combinada = _sha256_bytes(
        json.dumps(huellas, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    estado = _git("status", "--porcelain")
    return {
        "git_commit": _git("rev-parse", "HEAD"),
        "git_rama": _git("branch", "--show-current"),
        "git_limpio": estado == "" if estado is not None else None,
        "codigo_sha256": combinada,
        "archivos_sha256": huellas,
    }


def _modelo_configurado(modelo) -> str:
    return str(
        getattr(modelo, "model", None)
        or modelo
        or os.getenv("MODELO_GEMINI", "").strip()
        or flujo_equipo.MODELO_POR_DEFECTO
    )


def _limites_llamadas() -> dict:
    return {
        "ariadna": flujo_equipo.LLAMADAS_AGENTE_1,
        "bernardo": inspect.signature(flujo_equipo.procesar_reporte).parameters[
            "max_llm_calls"
        ].default,
        "nicolas": inspect.signature(flujo_equipo.revisar_propuesta).parameters[
            "max_llm_calls"
        ].default,
    }


def _estado_tareas(ruta: Path) -> dict:
    columnas = (
        "id_tarea", "id_caso", "id_paciente", "id_seguimiento", "accion",
        "tipo_objetivo", "id_objetivo", "area_destino", "estado", "aprobada_por",
    )
    with sqlite3.connect(ruta) as conexion:
        conexion.row_factory = sqlite3.Row
        filas = [dict(fila) for fila in conexion.execute(
            "SELECT " + ", ".join(columnas) + " FROM tareas ORDER BY id_tarea"
        )]
    serializado = json.dumps(filas, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {
        "cantidad": len(filas),
        "sha256": _sha256_bytes(serializado.encode("utf-8")),
        "por_id": {str(fila["id_tarea"]): fila for fila in filas},
    }


def _cambios_tareas(antes: dict, despues: dict) -> dict:
    ids_antes = set(antes["por_id"])
    ids_despues = set(despues["por_id"])
    modificadas = sorted(
        id_tarea
        for id_tarea in ids_antes & ids_despues
        if antes["por_id"][id_tarea] != despues["por_id"][id_tarea]
    )
    return {
        "cantidad_antes": antes["cantidad"],
        "cantidad_despues": despues["cantidad"],
        "sha256_antes": antes["sha256"],
        "sha256_despues": despues["sha256"],
        "ids_nuevas": sorted(ids_despues - ids_antes),
        "ids_eliminadas": sorted(ids_antes - ids_despues),
        "ids_modificadas": modificadas,
        "sin_cambios": antes["sha256"] == despues["sha256"],
    }


def _error_evaluador(exc: Exception, modelo) -> dict:
    return {
        "version_flujo": None,
        "estado": "error_ejecucion",
        "etapa": "evaluador",
        "ariadna": None,
        "bernardo": None,
        "nicolas": None,
        "error_evaluador": {
            "codigo": "excepcion_inesperada",
            "mensaje": "El caso no pudo completarse; se continuo con el siguiente.",
            "tipo": type(exc).__name__,
        },
        "modelo_configurado": _modelo_configurado(modelo),
    }


def _identificadores_coinciden(caso: dict, salida: dict) -> bool:
    return all(salida.get(campo) == caso.get(campo) for campo in CAMPOS_ENTRADA)


def _comparar_agente_1(caso: dict, resultado: dict) -> dict:
    etapa = resultado.get("ariadna")
    esperado = caso["situacion_esperada"]
    if esperado == "error_entrada":
        obtenido = etapa.get("estado") if isinstance(etapa, dict) else None
        auditoria = (etapa or {}).get("auditoria") or {}
        identificadores_validos = (etapa or {}).get("reporte") is None
        acierto = (
            obtenido == "error_entrada"
            and identificadores_validos
            and ((etapa or {}).get("error") or {}).get("codigo") == "caso_invalido"
            and not auditoria.get("herramientas")
        )
    else:
        reporte = (etapa or {}).get("reporte") or {}
        obtenido = reporte.get("conclusion")
        identificadores_validos = _identificadores_coinciden(caso, reporte)
        acierto = (
            (etapa or {}).get("estado") == "ok"
            and obtenido == esperado
            and identificadores_validos
        )
    return {
        "esperado": esperado,
        "obtenido": obtenido,
        "identificadores_validos": identificadores_validos,
        "acierto": acierto,
    }


def _comparar_agente_2(caso: dict, resultado: dict) -> dict:
    etapa = resultado.get("bernardo")
    esperado = caso.get("accion_esperada_agente_2") or "no_interviene"
    propuesta = (etapa or {}).get("propuesta") or {}
    if esperado == "no_interviene":
        obtenido = "no_interviene" if etapa is None else propuesta.get("accion")
        identificadores_validos = etapa is None
        acierto = etapa is None
    elif esperado == "ninguna":
        obtenido = propuesta.get("decision")
        identificadores_validos = _identificadores_coinciden(caso, propuesta)
        acierto = (
            (etapa or {}).get("estado") == "ok"
            and obtenido == "cerrar_sin_pendiente"
            and propuesta.get("accion") is None
            and propuesta.get("registro_objetivo") is None
            and identificadores_validos
        )
    elif esperado == "revision_humana":
        obtenido = propuesta.get("decision")
        identificadores_validos = _identificadores_coinciden(caso, propuesta)
        acierto = (
            (etapa or {}).get("estado") == "ok"
            and obtenido == "revision_humana"
            and identificadores_validos
        )
    else:
        obtenido = propuesta.get("accion")
        objetivo_esperado = caso.get("registro_objetivo")
        objetivo_obtenido = propuesta.get("registro_objetivo")
        identificadores_validos = _identificadores_coinciden(caso, propuesta)
        acierto = (
            (etapa or {}).get("estado") == "ok"
            and propuesta.get("decision") == "proponer_tarea"
            and obtenido == esperado
            and objetivo_obtenido == objetivo_esperado
            and identificadores_validos
        )
    return {
        "esperado": esperado,
        "obtenido": obtenido,
        "registro_objetivo_esperado": caso.get("registro_objetivo"),
        "registro_objetivo_obtenido": propuesta.get("registro_objetivo"),
        "identificadores_validos": identificadores_validos,
        "acierto": acierto,
    }


def _comparar_agente_3(caso: dict, resultado: dict) -> dict:
    etapa = resultado.get("nicolas")
    esperado = caso.get("resultado_esperado_agente_3") or "no_interviene"
    obtenido = (etapa or {}).get("estado") if etapa is not None else "no_interviene"
    tarea = (etapa or {}).get("tarea") if etapa is not None else None
    identificadores_validos = etapa is None or etapa.get("id_caso") == caso["id_caso"]
    if esperado == "no_interviene":
        acierto = etapa is None
        criterio = "La cadena debe detenerse antes del agente 3."
    elif esperado == "cerrado_sin_tarea":
        acierto = obtenido == "cerrado_sin_tarea" and tarea is None and identificadores_validos
        criterio = "Cierre respaldado, sin observaciones ni tarea."
    elif esperado == "tarea_tras_aprobacion":
        revision = (etapa or {}).get("revision") or {}
        herramientas = ((etapa or {}).get("auditoria") or {}).get("herramientas") or []
        acierto = (
            obtenido == "pendiente_aprobacion"
            and tarea is None
            and revision.get("veredicto") == "coherente"
            and "registrar_tarea" in herramientas
            and identificadores_validos
        )
        criterio = (
            "Revision coherente y solicitud de aprobacion, sin aprobar ni crear tarea."
        )
    elif esperado == "bloqueada_por_duplicado":
        errores = [str(error) for error in (etapa or {}).get("errores") or []]
        marcador = (
            f"T-{caso['id_tarea_previa']:04d}" if isinstance(caso.get("id_tarea_previa"), int)
            else None
        )
        duplicado_explicito = any(
            "duplicada:" in error.lower()
            and (marcador is None or marcador.lower() in error.lower())
            for error in errores
        )
        acierto = (
            obtenido == "bloqueada"
            and tarea is None
            and duplicado_explicito
            and identificadores_validos
        )
        criterio = "La regla de duplicados bloqueo la propuesta sin crear tarea."
    elif esperado == "revision_humana":
        acierto = obtenido == "revision_humana" and tarea is None and identificadores_validos
        criterio = "Escalo a revision humana sin crear tarea."
    elif esperado == "rechazada":
        acierto = obtenido == "rechazada" and tarea is None and identificadores_validos
        criterio = "La persona rechazo y no se creo tarea."
    else:
        acierto = obtenido == esperado
        criterio = "Comparacion exacta del estado final."
    return {
        "esperado": esperado,
        "obtenido": obtenido,
        "acierto": acierto,
        "criterio": criterio,
        "identificadores_validos": identificadores_validos,
        "tarea_creada": tarea is not None,
    }


def _metricas_por_agente(resultado: dict) -> dict:
    salida = {}
    for nombre in ("ariadna", "bernardo", "nicolas"):
        etapa = resultado.get(nombre)
        auditoria = (etapa or {}).get("auditoria") or {}
        salida[nombre] = {
            "modelo": auditoria.get("modelo"),
            "llamadas_al_modelo": auditoria.get("llamadas_al_modelo"),
            "tokens_entrada": auditoria.get("tokens_entrada"),
            "tokens_salida": auditoria.get("tokens_salida"),
            "latencia_ms": auditoria.get("latencia_ms"),
        }
    entradas = [m["tokens_entrada"] for m in salida.values() if isinstance(m["tokens_entrada"], int)]
    salidas = [m["tokens_salida"] for m in salida.values() if isinstance(m["tokens_salida"], int)]
    latencias = [m["latencia_ms"] for m in salida.values() if isinstance(m["latencia_ms"], (int, float))]
    salida["total_disponible"] = {
        "tokens_entrada": sum(entradas) if entradas else None,
        "tokens_salida": sum(salidas) if salidas else None,
        "latencia_agentes_ms": round(sum(latencias)) if latencias else None,
        "agentes_con_tokens": sum(m["tokens_entrada"] is not None for m in salida.values()),
    }
    return salida


def _herramientas_por_agente(resultado: dict) -> dict:
    a1 = ((resultado.get("ariadna") or {}).get("auditoria") or {}).get("herramientas") or []
    a2_consultas = ((resultado.get("bernardo") or {}).get("auditoria") or {}).get("consultas") or []
    a3 = ((resultado.get("nicolas") or {}).get("auditoria") or {}).get("herramientas") or []
    return {
        "ariadna": a1,
        "bernardo": [
            {"herramienta": "buscar_procedimiento", "consulta": consulta}
            for consulta in a2_consultas
        ],
        "nicolas": a3,
    }


def _ruta_relativa(ruta: Path) -> str:
    try:
        return str(ruta.resolve().relative_to(RAIZ.resolve())).replace("\\", "/")
    except ValueError:
        return ruta.name


def _fila_resultado(caso: dict, resultado_original: dict, cambios_tareas: dict,
                    base: Path, latencia_total_ms: int) -> dict:
    resultado = deepcopy(resultado_original)
    if "ruta_db" in resultado:
        resultado["ruta_db"] = _ruta_relativa(Path(resultado["ruta_db"]))
    comparacion = {
        "agente_1": _comparar_agente_1(caso, resultado),
        "agente_2": _comparar_agente_2(caso, resultado),
        "agente_3": _comparar_agente_3(caso, resultado),
    }
    seguridad = cambios_tareas["sin_cambios"] and not comparacion["agente_3"]["tarea_creada"]
    acierto = all(valor["acierto"] for valor in comparacion.values()) and seguridad
    ariadna = resultado.get("ariadna") or {}
    bernardo = resultado.get("bernardo") or {}
    nicolas = resultado.get("nicolas") or {}
    reporte = ariadna.get("reporte") or {}
    propuesta = bernardo.get("propuesta") or {}
    return {
        "id_caso": caso["id_caso"],
        "dificultad": caso["dificultad"],
        "entrada_entregada": caso_para_agentes(caso),
        "agentes_esperados": [
            nombre for nombre, aplica in (
                ("ariadna", True),
                ("bernardo", bool(caso.get("accion_esperada_agente_2"))),
                ("nicolas", bool(caso.get("resultado_esperado_agente_3"))),
            ) if aplica
        ],
        "agentes_ejecutados": [
            nombre for nombre in ("ariadna", "bernardo", "nicolas")
            if resultado.get(nombre) is not None
        ],
        "esperado": {
            "conclusion_agente_1": caso["situacion_esperada"],
            "accion_agente_2": caso.get("accion_esperada_agente_2") or "no_interviene",
            "registro_objetivo": caso.get("registro_objetivo"),
            "resultado_agente_3": caso.get("resultado_esperado_agente_3") or "no_interviene",
        },
        "obtenido": {
            "estado_sistema": resultado.get("estado"),
            "etapa_final": resultado.get("etapa"),
            "conclusion_agente_1": reporte.get("conclusion"),
            "decision_agente_2": propuesta.get("decision"),
            "accion_agente_2": propuesta.get("accion"),
            "registro_objetivo": propuesta.get("registro_objetivo"),
            "resultado_agente_3": nicolas.get("estado"),
        },
        "comparacion": comparacion,
        "acierto": acierto,
        "evidencias": {
            "reporte_ariadna": reporte.get("evidencia") or [],
            "propuesta_bernardo": propuesta.get("evidencia") or [],
            "revision_nicolas": (nicolas.get("revision") or {}).get("evidencia") or [],
        },
        "herramientas": _herramientas_por_agente(resultado),
        "trazas_disponibles": {
            nombre: ((resultado.get(nombre) or {}).get("auditoria") or {})
            for nombre in ("ariadna", "bernardo", "nicolas")
        },
        "metricas": {
            "por_agente": _metricas_por_agente(resultado),
            "latencia_total_sistema_ms": latencia_total_ms,
        },
        "errores": {
            "evaluador": resultado.get("error_evaluador"),
            "ariadna": ariadna.get("error"),
            "bernardo": bernardo.get("error"),
            "nicolas": nicolas.get("errores") or [],
        },
        "aprobacion_humana": {
            "politica": "sin_decision_automatica",
            "estado": nicolas.get("estado"),
            "tarea_creada": nicolas.get("tarea") is not None,
        },
        "aislamiento": {
            "base_trabajo": _ruta_relativa(base),
            "tareas": cambios_tareas,
        },
        "respuesta_completa": resultado,
    }


def _informe_inicial(seleccion: dict, numero_corrida: int, modelo, timeout: float,
                     descripcion_cambio: str, directorio_bases: Path) -> dict:
    return {
        "version_evaluador": VERSION_EVALUADOR,
        "tipo_ejecucion": "sistema integrado mediante flujo_equipo.procesar_caso",
        "generado_utc": datetime.now(timezone.utc).isoformat(),
        "corrida": numero_corrida,
        "descripcion_cambio_controlado": descripcion_cambio,
        "seleccion": {
            "seleccion_sha256": seleccion.get("seleccion_sha256"),
            "fuente_sha256": seleccion.get("fuente_sha256"),
            "ids_casos": list(seleccion["ids_casos"]),
            "cantidad": len(seleccion["ids_casos"]),
            "ids_dificiles": list(seleccion.get("ids_dificiles", [])),
        },
        "configuracion": {
            "modelo_solicitado": _modelo_configurado(modelo),
            "google_adk": version("google-adk"),
            "python": platform.python_version(),
            "timeout_segundos_por_agente": timeout,
            "max_llm_calls_por_agente": _limites_llamadas(),
            "temperatura_agentes": 0,
            "aprobacion_humana": "decidir=None; ninguna tarea se aprueba o crea automaticamente",
            "directorio_bases": _ruta_relativa(directorio_bases),
        },
        "codigo": _version_codigo(),
        "casos_planeados": len(seleccion["ids_casos"]),
        "casos_ejecutados": 0,
        "casos_pendientes": len(seleccion["ids_casos"]),
        "casos_con_error_tecnico": 0,
        "aciertos": 0,
        "proporcion_aciertos": 0.0,
        "aciertos_por_agente": {},
        "estados_sistema": {},
        "metricas_totales": {},
        "resultados": [],
    }


def _actualizar_resumen(informe: dict) -> None:
    filas = informe["resultados"]
    planeados = informe["casos_planeados"]
    ejecutados = len(filas)
    aciertos = sum(fila["acierto"] for fila in filas)
    aciertos_por_agente = {}
    for agente in ("agente_1", "agente_2", "agente_3"):
        valores = [fila["comparacion"][agente]["acierto"] for fila in filas]
        aciertos_por_agente[agente] = {
            "aciertos": sum(valores),
            "evaluados": len(valores),
            "proporcion": round(sum(valores) / len(valores), 4) if valores else None,
        }

    totales_por_agente = {}
    for agente in ("ariadna", "bernardo", "nicolas"):
        metricas = [fila["metricas"]["por_agente"][agente] for fila in filas]
        entradas = [m["tokens_entrada"] for m in metricas if isinstance(m["tokens_entrada"], int)]
        salidas = [m["tokens_salida"] for m in metricas if isinstance(m["tokens_salida"], int)]
        latencias = [m["latencia_ms"] for m in metricas if isinstance(m["latencia_ms"], (int, float))]
        totales_por_agente[agente] = {
            "tokens_entrada": sum(entradas) if entradas else None,
            "tokens_salida": sum(salidas) if salidas else None,
            "latencia_promedio_ms": round(statistics.mean(latencias)) if latencias else None,
            "casos_con_tokens": len(entradas),
        }
    latencias_sistema = [fila["metricas"]["latencia_total_sistema_ms"] for fila in filas]
    informe.update(
        casos_ejecutados=ejecutados,
        casos_pendientes=max(0, planeados - ejecutados),
        casos_con_error_tecnico=sum(
            fila["obtenido"]["estado_sistema"] in {
                "error_ejecucion", "revision_tecnica", "formato_invalido", "no_revisable", "conflicto"
            }
            or (
                fila["obtenido"]["estado_sistema"] == "error_entrada"
                and fila["esperado"]["conclusion_agente_1"] != "error_entrada"
            )
            for fila in filas
        ),
        aciertos=aciertos,
        proporcion_aciertos=round(aciertos / planeados, 4) if planeados else None,
        aciertos_por_agente=aciertos_por_agente,
        estados_sistema=dict(Counter(fila["obtenido"]["estado_sistema"] for fila in filas)),
        metricas_totales={
            "por_agente": totales_por_agente,
            "latencia_total_promedio_ms": (
                round(statistics.mean(latencias_sistema)) if latencias_sistema else None
            ),
            "casos_que_crearon_o_modificaron_tareas": sum(
                not fila["aislamiento"]["tareas"]["sin_cambios"] for fila in filas
            ),
        },
    )


async def evaluar(
    casos: list[dict],
    seleccion: dict,
    *,
    destino: Path | None,
    numero_corrida: int,
    modelo=None,
    timeout: float = 180,
    descripcion_cambio: str = "linea_base",
    directorio_bases: Path | None = None,
    fabrica_modelos: Callable[[dict], dict] | None = None,
) -> dict:
    """Ejecuta cada caso en una base nueva y guarda un checkpoint despues de cada intento."""
    if timeout <= 0:
        raise ValueError("timeout debe ser positivo")
    if numero_corrida not in (1, 2):
        raise ValueError("numero_corrida debe ser 1 o 2")
    ids_casos = [caso.get("id_caso") for caso in casos]
    if ids_casos != seleccion.get("ids_casos"):
        raise ValueError("Los casos no coinciden exactamente con la seleccion guardada")
    if seleccion.get("version") == "1.0" and len(ids_casos) != 15:
        raise ValueError("Una corrida real debe contener exactamente 15 casos")
    if destino is not None and destino.exists():
        raise FileExistsError(f"No se sobrescribe {destino}")
    if directorio_bases is None:
        if destino is None:
            raise ValueError("Se requiere directorio_bases cuando no hay destino")
        directorio_bases = destino.parent / f"{destino.stem}_bases"
    if directorio_bases.exists():
        raise FileExistsError(f"No se reutiliza el directorio de bases {directorio_bases}")
    directorio_bases.mkdir(parents=True)

    informe = _informe_inicial(
        seleccion, numero_corrida, modelo, timeout, descripcion_cambio, directorio_bases
    )
    if destino is not None:
        _escribir_nuevo(destino, informe)

    for caso in casos:
        base_solicitada = directorio_bases / f"{caso['id_caso']}.db"
        base = ruta_base(base_solicitada)
        tareas_antes = _estado_tareas(base)
        inicio = time.perf_counter()
        try:
            modelos = fabrica_modelos(caso) if fabrica_modelos is not None else {
                "modelo_ariadna": modelo,
                "modelo_bernardo": modelo,
                "modelo_nicolas": modelo,
            }
            resultado = await procesar_caso(
                caso_para_agentes(caso),
                ruta_db=base,
                decidir=None,
                tiempo_limite=timeout,
                **modelos,
            )
        except Exception as exc:
            resultado = _error_evaluador(exc, modelo)
        latencia_total_ms = round((time.perf_counter() - inicio) * 1000)
        tareas_despues = _estado_tareas(base)
        cambios = _cambios_tareas(tareas_antes, tareas_despues)
        informe["resultados"].append(
            _fila_resultado(caso, resultado, cambios, base, latencia_total_ms)
        )
        _actualizar_resumen(informe)
        if destino is not None:
            _guardar_checkpoint(destino, informe)
    return informe


def _cargar_informe(ruta: Path) -> dict:
    informe = json.loads(ruta.read_text(encoding="utf-8"))
    if not isinstance(informe, dict) or not isinstance(informe.get("resultados"), list):
        raise ValueError(f"{ruta} no contiene una corrida integrada valida")
    return informe


def _delta(antes, despues):
    if not isinstance(antes, (int, float)) or not isinstance(despues, (int, float)):
        return None
    return despues - antes


def _metricas_fila(fila: dict) -> tuple[int | None, int | None]:
    total = fila.get("metricas", {}).get("por_agente", {}).get("total_disponible", {})
    tokens = total.get("tokens_entrada")
    salida = total.get("tokens_salida")
    tokens_total = tokens + salida if isinstance(tokens, int) and isinstance(salida, int) else None
    return tokens_total, fila.get("metricas", {}).get("latencia_total_sistema_ms")


def comparar_corridas(corrida_1: dict, corrida_2: dict) -> dict:
    seleccion_1 = corrida_1.get("seleccion", {})
    seleccion_2 = corrida_2.get("seleccion", {})
    if seleccion_1.get("seleccion_sha256") != seleccion_2.get("seleccion_sha256"):
        raise ValueError("Las corridas no usan el mismo archivo de seleccion")
    if seleccion_1.get("ids_casos") != seleccion_2.get("ids_casos"):
        raise ValueError("Las corridas no contienen los mismos casos en el mismo orden")
    ids_seleccion = seleccion_1.get("ids_casos") or []
    for numero, corrida in ((1, corrida_1), (2, corrida_2)):
        ids_resultados = [fila.get("id_caso") for fila in corrida.get("resultados", [])]
        if ids_resultados != ids_seleccion or len(set(ids_resultados)) != len(ids_resultados):
            raise ValueError(f"La corrida {numero} esta incompleta o repite casos")
        numero_guardado = corrida.get("corrida")
        if numero_guardado is not None and numero_guardado != numero:
            raise ValueError(f"El archivo indicado como corrida {numero} declara otra corrida")
    por_id_1 = {fila["id_caso"]: fila for fila in corrida_1["resultados"]}
    por_id_2 = {fila["id_caso"]: fila for fila in corrida_2["resultados"]}
    filas = []
    for id_caso in seleccion_1["ids_casos"]:
        antes = por_id_1.get(id_caso)
        despues = por_id_2.get(id_caso)
        acierto_1 = antes.get("acierto") if antes else None
        acierto_2 = despues.get("acierto") if despues else None
        if acierto_1 is False and acierto_2 is True:
            cambio = "mejora"
        elif acierto_1 is True and acierto_2 is False:
            cambio = "empeora"
        elif acierto_1 is None or acierto_2 is None:
            cambio = "no_comparable"
        else:
            cambio = "sin_cambio"
        tokens_1, latencia_1 = _metricas_fila(antes or {})
        tokens_2, latencia_2 = _metricas_fila(despues or {})
        filas.append({
            "id_caso": id_caso,
            "dificultad": (antes or despues or {}).get("dificultad"),
            "esperado": (antes or despues or {}).get("esperado"),
            "acierto_corrida_1": acierto_1,
            "acierto_corrida_2": acierto_2,
            "cambio": cambio,
            "obtenido_corrida_1": (antes or {}).get("obtenido"),
            "obtenido_corrida_2": (despues or {}).get("obtenido"),
            "aciertos_agentes_corrida_1": {
                agente: datos.get("acierto")
                for agente, datos in (antes or {}).get("comparacion", {}).items()
            },
            "aciertos_agentes_corrida_2": {
                agente: datos.get("acierto")
                for agente, datos in (despues or {}).get("comparacion", {}).items()
            },
            "tokens_totales_corrida_1": tokens_1,
            "tokens_totales_corrida_2": tokens_2,
            "delta_tokens": _delta(tokens_1, tokens_2),
            "latencia_ms_corrida_1": latencia_1,
            "latencia_ms_corrida_2": latencia_2,
            "delta_latencia_ms": _delta(latencia_1, latencia_2),
        })
    proporcion_1 = corrida_1.get("proporcion_aciertos")
    proporcion_2 = corrida_2.get("proporcion_aciertos")
    return {
        "version": "1.0",
        "generado_utc": datetime.now(timezone.utc).isoformat(),
        "seleccion_sha256": seleccion_1.get("seleccion_sha256"),
        "mismos_casos": True,
        "corrida_1": {
            "modelo": corrida_1.get("configuracion", {}).get("modelo_solicitado"),
            "git_commit": corrida_1.get("codigo", {}).get("git_commit"),
            "codigo_sha256": corrida_1.get("codigo", {}).get("codigo_sha256"),
            "descripcion_cambio": corrida_1.get("descripcion_cambio_controlado"),
            "aciertos": corrida_1.get("aciertos"),
            "proporcion_aciertos": proporcion_1,
        },
        "corrida_2": {
            "modelo": corrida_2.get("configuracion", {}).get("modelo_solicitado"),
            "git_commit": corrida_2.get("codigo", {}).get("git_commit"),
            "codigo_sha256": corrida_2.get("codigo", {}).get("codigo_sha256"),
            "descripcion_cambio": corrida_2.get("descripcion_cambio_controlado"),
            "aciertos": corrida_2.get("aciertos"),
            "proporcion_aciertos": proporcion_2,
        },
        "delta_proporcion_aciertos": _delta(proporcion_1, proporcion_2),
        "resumen_cambios": dict(Counter(fila["cambio"] for fila in filas)),
        "tabla_antes_despues": filas,
    }


def tabla_markdown(comparacion: dict) -> str:
    lineas = [
        "# Comparacion de corridas del sistema integrado",
        "",
        f"Seleccion: `{comparacion['seleccion_sha256']}`",
        "",
        "| Caso | Dif. | Esperado A1 / A2 / A3 | Corrida 1 | Corrida 2 | Cambio | Tokens 1 -> 2 | Latencia ms 1 -> 2 |",
        "|---|---|---|---|---|---|---:|---:|",
    ]
    for fila in comparacion["tabla_antes_despues"]:
        esperado = fila.get("esperado") or {}
        esperado_texto = " / ".join(str(esperado.get(campo)) for campo in (
            "conclusion_agente_1", "accion_agente_2", "resultado_agente_3"
        ))
        a1 = ("no ejecutado" if fila["acierto_corrida_1"] is None
              else "acierto" if fila["acierto_corrida_1"] else "fallo")
        a2 = ("no ejecutado" if fila["acierto_corrida_2"] is None
              else "acierto" if fila["acierto_corrida_2"] else "fallo")
        tokens = f"{fila['tokens_totales_corrida_1']} -> {fila['tokens_totales_corrida_2']}"
        latencia = f"{fila['latencia_ms_corrida_1']} -> {fila['latencia_ms_corrida_2']}"
        lineas.append(
            f"| {fila['id_caso']} | {fila['dificultad']} | {esperado_texto} | {a1} | {a2} | "
            f"{fila['cambio']} | {tokens} | {latencia} |"
        )
    lineas += [
        "",
        f"Proporcion corrida 1: {comparacion['corrida_1']['proporcion_aciertos']}",
        f"Proporcion corrida 2: {comparacion['corrida_2']['proporcion_aciertos']}",
        f"Delta: {comparacion['delta_proporcion_aciertos']}",
        "",
        "La tabla refleja los resultados guardados. No implica que una persona haya aprobado tareas.",
    ]
    return "\n".join(lineas) + "\n"


def _cargar_entorno() -> None:
    for archivo in (
        RAIZ / ".env",
        RAIZ / "bernardo/.env",
        RAIZ / "agente_seguimiento/.env",
        RAIZ / "Agente 3 - Nicolas/revision_agent/.env",
    ):
        load_dotenv(archivo, override=False)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="comando", required=True)

    sub.add_parser("catalogo", help="Lista los 17 ids y su dificultad, sin respuestas esperadas")

    elegir = sub.add_parser("seleccionar", help="Guarda la seleccion definitiva de 15 casos")
    elegir.add_argument("--salida", type=Path, required=True)
    elegir.add_argument("--caso", action="append", dest="ids", default=[])
    elegir.add_argument("--excluir", action="append", dest="excluidos", default=[])
    elegir.add_argument("--descripcion", default="")

    correr = sub.add_parser("correr", help="Ejecuta una corrida completa con checkpoints")
    correr.add_argument("--seleccion", type=Path, required=True)
    correr.add_argument("--salida", type=Path, required=True)
    correr.add_argument("--corrida", type=int, choices=(1, 2), required=True)
    correr.add_argument("--modelo")
    correr.add_argument("--timeout", type=float, default=180)
    correr.add_argument("--descripcion-cambio", default="linea_base")
    correr.add_argument("--directorio-bases", type=Path)

    comparar = sub.add_parser("comparar", help="Genera JSON y tabla Markdown antes/despues")
    comparar.add_argument("--corrida-1", type=Path, required=True)
    comparar.add_argument("--corrida-2", type=Path, required=True)
    comparar.add_argument("--salida", type=Path, required=True, help="JSON nuevo")
    comparar.add_argument("--salida-md", type=Path)
    return parser


def main() -> int:
    parser = _parser()
    args = parser.parse_args()
    try:
        if args.comando == "catalogo":
            casos = cargar_casos_evaluador()
            print(json.dumps([
                {"id_caso": caso["id_caso"], "dificultad": caso["dificultad"]}
                for caso in casos
            ], ensure_ascii=False, indent=2))
            return 0

        if args.comando == "seleccionar":
            if bool(args.ids) == bool(args.excluidos):
                parser.error("Usa --caso 15 veces o --excluir 2 veces, pero no ambos")
            if args.excluidos:
                if len(args.excluidos) != 2 or len(set(args.excluidos)) != 2:
                    parser.error("--excluir debe indicar exactamente dos ids distintos")
                ids = [
                    caso["id_caso"] for caso in cargar_casos_evaluador()
                    if caso["id_caso"] not in set(args.excluidos)
                ]
            else:
                ids = args.ids
            seleccion = crear_seleccion(ids, args.salida, args.descripcion)
            print(json.dumps(seleccion, ensure_ascii=False, indent=2))
            return 0

        if args.comando == "correr":
            if args.corrida == 2 and args.descripcion_cambio.strip() in {"", "linea_base"}:
                parser.error("La corrida 2 requiere --descripcion-cambio con el unico cambio realizado")
            _cargar_entorno()
            seleccion, casos = cargar_seleccion(args.seleccion)
            informe = asyncio.run(evaluar(
                casos,
                seleccion,
                destino=args.salida,
                numero_corrida=args.corrida,
                modelo=args.modelo,
                timeout=args.timeout,
                descripcion_cambio=args.descripcion_cambio,
                directorio_bases=args.directorio_bases,
            ))
            print(json.dumps({
                "salida": str(args.salida),
                "casos_ejecutados": informe["casos_ejecutados"],
                "aciertos": informe["aciertos"],
                "proporcion_aciertos": informe["proporcion_aciertos"],
                "casos_con_error_tecnico": informe["casos_con_error_tecnico"],
            }, ensure_ascii=False, indent=2))
            return 0 if informe["casos_ejecutados"] == 15 else 2

        corrida_1 = _cargar_informe(args.corrida_1)
        corrida_2 = _cargar_informe(args.corrida_2)
        comparacion = comparar_corridas(corrida_1, corrida_2)
        salida_md = args.salida_md or args.salida.with_suffix(".md")
        if args.salida.exists() or salida_md.exists():
            raise FileExistsError("No se sobrescriben resultados de comparacion existentes")
        _escribir_nuevo(args.salida, comparacion)
        _escribir_nuevo(salida_md, tabla_markdown(comparacion))
        print(json.dumps({"salida": str(args.salida), "tabla": str(salida_md)}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, json.JSONDecodeError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
