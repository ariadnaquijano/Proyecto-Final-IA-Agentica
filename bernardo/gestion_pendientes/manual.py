import json
import re
import unicodedata
from copy import deepcopy
from pathlib import Path

MANUAL = json.loads(Path(__file__).with_name("manual.json").read_text(encoding="utf-8"))


def palabras(texto):
    normalizado = unicodedata.normalize("NFKD", texto.lower())
    sin_acentos = "".join(letra for letra in normalizado if not unicodedata.combining(letra))
    tokens = set(re.findall(r"[a-z]{4,}", sin_acentos)) - {
        "para", "cuando", "como", "entre", "sobre", "tiene", "esta", "persona"
    }
    # Variantes administrativas frecuentes, sin añadir reglas al corpus.
    equivalencias = {
        "confirmadas": "confirmada", "confirmados": "confirmada", "confirmado": "confirmada",
        "agendadas": "agendada", "agendados": "agendada", "agendado": "agendada",
        "itinerarios": "itinerario", "solicitudes": "solicitud",
        "fechas": "fecha", "cupos": "cupo", "reprogramaciones": "reprogramacion",
        "reprogramada": "reprogramacion", "reprogramadas": "reprogramacion",
        "reprogramado": "reprogramacion", "reprogramados": "reprogramacion",
        "reprogramar": "reprogramacion",
    }
    return {equivalencias.get(token, token) for token in tokens}


def buscar_procedimiento(pregunta: str) -> dict:
    """Busca una regla administrativa y devuelve hasta dos apartados con su fuente."""
    if not isinstance(pregunta, str):
        raise ValueError("pregunta debe ser texto")
    consulta = palabras(pregunta)
    resultados = []
    for fragmento in MANUAL["fragmentos"]:
        claves = palabras(fragmento["terminos"])
        # La recepción genérica de una solicitud no debe desplazar a la regla
        # específica de disponibilidad cuando ambas aparecen en la pregunta.
        puntos = sum(1 if palabra in {"solicitud", "recepcion"} else 3
                     for palabra in consulta & claves)
        puntos += len(consulta & palabras(fragmento["resumen"]))
        if puntos:
            resultados.append((puntos, fragmento))
    resultados.sort(key=lambda par: par[0], reverse=True)
    fuente = {k: v for k, v in MANUAL.items() if k != "fragmentos"}
    return deepcopy({"fuente": fuente, "coincidencias": [f for _, f in resultados[:2]]})
