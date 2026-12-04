"""Validacion de entrada, contrato de Bernardo y trazabilidad de evidencia."""

from __future__ import annotations

import json
import re

from .datos import detalle_evidencia


IDENTIFICADORES = ("id_caso", "id_paciente", "id_seguimiento")
LONGITUD_MAXIMA_IDENTIFICADOR = 64
PATRON_IDENTIFICADOR = re.compile(
    rf"[A-Za-z0-9][A-Za-z0-9._-]{{0,{LONGITUD_MAXIMA_IDENTIFICADOR - 1}}}"
)
CONCLUSIONES = {
    "seguimiento_completado",
    "reprogramacion",
    "posible_interrupcion",
    "informacion_insuficiente",
}


def cargar_json(texto: str):
    """Carga JSON estricto: rechaza claves repetidas y constantes no estandar."""
    def pares_sin_repetidos(pares):
        objeto = {}
        for clave, valor in pares:
            if clave in objeto:
                raise ValueError(f"Campo JSON repetido: {clave}")
            objeto[clave] = valor
        return objeto

    def constante_invalida(valor):
        raise ValueError(f"Constante JSON no valida: {valor}")

    return json.loads(texto, object_pairs_hook=pares_sin_repetidos, parse_constant=constante_invalida)


def _texto(valor, campo: str) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"{campo} debe ser texto no vacio")
    return valor.strip()


def _identificador(valor, campo: str) -> str:
    texto = _texto(valor, campo)
    if texto != valor or PATRON_IDENTIFICADOR.fullmatch(texto) is None:
        raise ValueError(
            f"{campo} debe ser un identificador de hasta {LONGITUD_MAXIMA_IDENTIFICADOR} "
            "caracteres, sin espacios, usando solo letras ASCII, numeros, punto, guion o guion bajo"
        )
    return texto


def validar_caso(caso) -> dict:
    if not isinstance(caso, dict):
        raise ValueError("El caso debe ser un objeto JSON")
    faltantes = set(IDENTIFICADORES) - caso.keys()
    if faltantes:
        raise ValueError(f"Faltan campos del caso: {', '.join(sorted(faltantes))}")
    if caso.keys() - set(IDENTIFICADORES):
        raise ValueError("El caso solo admite id_caso, id_paciente e id_seguimiento")
    return {campo: _identificador(caso[campo], campo) for campo in IDENTIFICADORES}


def validar_y_normalizar_reporte(reporte, caso: dict, consultados: dict[str, dict]) -> dict:
    """Valida el contrato y deriva cada detalle de la instantanea realmente leida."""
    if not isinstance(reporte, dict):
        raise ValueError("El reporte debe ser un objeto JSON")
    requeridos = {*IDENTIFICADORES, "conclusion", "evidencia", "datos_faltantes"}
    faltantes = requeridos - reporte.keys()
    if faltantes:
        raise ValueError(f"Faltan campos del reporte: {', '.join(sorted(faltantes))}")
    for campo in IDENTIFICADORES:
        valor = _texto(reporte[campo], campo)
        if valor != caso[campo]:
            raise ValueError(f"{campo} no coincide con el caso")

    conclusion = _texto(reporte["conclusion"], "conclusion")
    if conclusion not in CONCLUSIONES:
        raise ValueError(f"conclusion debe ser una de {sorted(CONCLUSIONES)}")
    evidencia = reporte["evidencia"]
    if not isinstance(evidencia, list):
        raise ValueError("evidencia debe ser una lista")
    if conclusion != "informacion_insuficiente" and not evidencia:
        raise ValueError("Una conclusion sustantiva requiere evidencia")

    vistos = set()
    evidencia_normalizada = []
    for indice, item in enumerate(evidencia):
        if not isinstance(item, dict):
            raise ValueError(f"evidencia[{indice}] debe ser un objeto")
        id_registro = _texto(item.get("id"), f"evidencia[{indice}].id")
        if id_registro in vistos:
            raise ValueError("La evidencia contiene identificadores repetidos")
        vistos.add(id_registro)
        instantanea = consultados.get(id_registro)
        if instantanea is None:
            raise ValueError(f"La evidencia {id_registro} no fue consultada en esta ejecucion")
        if instantanea["registro"].get("id_paciente") != caso["id_paciente"]:
            raise ValueError(f"La evidencia {id_registro} no pertenece al paciente")
        evidencia_normalizada.append(
            {
                "id": id_registro,
                "detalle": detalle_evidencia(
                    instantanea["tipo"], instantanea["registro"], caso["id_seguimiento"]
                ),
            }
        )

    datos_faltantes = reporte["datos_faltantes"]
    if not isinstance(datos_faltantes, list):
        raise ValueError("datos_faltantes debe ser una lista")
    faltantes_normalizados = []
    for indice, dato in enumerate(datos_faltantes):
        texto = _texto(dato, f"datos_faltantes[{indice}]")
        if texto not in faltantes_normalizados:
            faltantes_normalizados.append(texto)
    if conclusion == "informacion_insuficiente" and not faltantes_normalizados:
        raise ValueError("informacion_insuficiente debe indicar al menos un dato faltante")

    return {
        "id_caso": caso["id_caso"],
        "id_paciente": caso["id_paciente"],
        "id_seguimiento": caso["id_seguimiento"],
        "conclusion": conclusion,
        "evidencia": evidencia_normalizada,
        "datos_faltantes": faltantes_normalizados,
    }


def reporte_conservador(caso: dict, motivo: str) -> dict:
    return {
        **caso,
        "conclusion": "informacion_insuficiente",
        "evidencia": [],
        "datos_faltantes": [f"La salida del agente no supero la validacion tecnica: {motivo}"],
    }
