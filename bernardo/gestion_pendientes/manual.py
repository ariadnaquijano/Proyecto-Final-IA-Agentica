import json
import re
import unicodedata
from copy import deepcopy
from pathlib import Path

from . import rag_core

MAXIMO = 2                        # apartados por búsqueda
_semantica_no_disponible = None   # motivo, si el índice vectorial falló en este proceso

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


def _puntuados(pregunta) -> list:
    """Pares (puntos, apartado) de los apartados que comparten palabras con la pregunta."""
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
    return resultados


def _por_terminos(pregunta) -> list:
    return [fragmento for _, fragmento in _puntuados(pregunta)]


def preparar_indice() -> dict:
    """Carga el modelo de embeddings y el índice vectorial. Devuelve cómo quedó la búsqueda.

    El servicio la llama antes de empezar a contar el tiempo de un caso: la primera carga del
    modelo local tarda varios segundos y no es parte del trabajo del agente sobre ese caso.
    """
    global _semantica_no_disponible
    if _semantica_no_disponible is None:
        try:
            rag_core.cercanos("disponibilidad de citas", MANUAL, palabras, 1)
        except Exception as exc:
            _semantica_no_disponible = type(exc).__name__
    if _semantica_no_disponible:
        return {"modo": "terminos",
                "motivo": f"búsqueda por significado no disponible ({_semantica_no_disponible})"}
    return {"modo": "hibrida", "embeddings": rag_core.tipo_de_embeddings(),
            "similitud_minima": rag_core.similitud_minima()}


def buscar_procedimiento(pregunta: str) -> dict:
    """Busca en el manual de procedimientos y devuelve hasta dos apartados con su fuente.

    Es una búsqueda híbrida. Primero van los apartados que coinciden por términos; si dos
    empatan, va antes el más cercano por significado (embeddings en ChromaDB). Si quedan lugares,
    se completan con los más cercanos por significado.
    En cada apartado, "coincidencia" dice cómo se encontró, "similitud" qué tan cercano es a la
    pregunta (0 a 1) y "acciones" qué acciones administrativas respalda. Un apartado solo
    fundamenta las acciones que lista. "procedimiento", "seccion" y "hoja" dicen dónde está en el
    manual. "nota", si viene, es un comentario del equipo sobre su alcance: no es texto del manual.
    """
    global _semantica_no_disponible
    if not isinstance(pregunta, str):
        raise ValueError("pregunta debe ser texto")
    puntuados = _puntuados(pregunta)
    similitudes, minima, busqueda = {}, None, {"modo": "terminos"}
    if palabras(pregunta) and _semantica_no_disponible is None:
        try:
            similitudes = dict(rag_core.cercanos(pregunta, MANUAL, palabras, len(MANUAL["fragmentos"])))
            minima = rag_core.similitud_minima()
            busqueda = {"modo": "hibrida", "embeddings": rag_core.tipo_de_embeddings(), "similitud_minima": minima}
        except Exception as exc:
            # Sin índice vectorial (falta instalar algo, no hay modelo o falló la API) la búsqueda
            # sigue por términos y lo dice, en lugar de dejar al agente sin herramienta.
            _semantica_no_disponible = type(exc).__name__
            similitudes, minima = {}, None
    # Con los mismos puntos va antes el apartado más cercano por significado. Sin índice vectorial
    # todas las similitudes valen 0 y el empate se queda en el orden del catálogo.
    puntuados.sort(key=lambda par: (par[0], similitudes.get(par[1]["id"], 0.0)), reverse=True)
    elegidos = [(fragmento, "terminos") for _, fragmento in puntuados[:MAXIMO]]
    if minima is not None:
        ya = {fragmento["id"] for fragmento, _ in elegidos}
        for fragmento in sorted(MANUAL["fragmentos"], key=lambda f: similitudes.get(f["id"], 0.0), reverse=True):
            if len(elegidos) >= MAXIMO:
                break
            if fragmento["id"] not in ya and similitudes.get(fragmento["id"], 0.0) >= minima:
                elegidos.append((fragmento, "semantica"))
    if _semantica_no_disponible:
        busqueda = {"modo": "terminos",
                    "motivo": f"búsqueda por significado no disponible ({_semantica_no_disponible})"}
    coincidencias = []
    for fragmento, como in elegidos:
        apartado = dict(fragmento, coincidencia=como)
        if fragmento["id"] in similitudes:
            apartado["similitud"] = similitudes[fragmento["id"]]
        coincidencias.append(apartado)
    fuente = {k: v for k, v in MANUAL.items() if k != "fragmentos"}
    return deepcopy({"fuente": fuente, "coincidencias": coincidencias, "busqueda": busqueda})
