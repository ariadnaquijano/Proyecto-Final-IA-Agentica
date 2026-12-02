"""Índice vectorial del manual: embeddings y ChromaDB, como en el Lab 6 y el kit del hackathon.

La variable EMBEDDINGS elige el modelo de embeddings, igual que en el kit de clase:
- "local" (por defecto): intfloat/multilingual-e5-small con sentence-transformers. Sin cuota.
- "gemini": gemini-embedding-001 con la API de Gemini (usa GOOGLE_API_KEY).
- "prueba": vectores deterministas sin modelo. Solo para las pruebas automáticas.

El índice se guarda en bernardo/chroma_db/ (git lo ignora) y se reconstruye solo cuando cambia
manual.json o el tipo de embeddings. `python ingest.py` lo construye y permite probarlo a mano.
"""

import hashlib
import json
import math
import os
from pathlib import Path

CARPETA_INDICE = Path(__file__).resolve().parent.parent / "chroma_db"   # ruta absoluta: adk web corre desde otra carpeta
EMBEDDINGS_LOCAL = "intfloat/multilingual-e5-small"
EMBEDDINGS_GEMINI = "gemini-embedding-001"
# Similitud coseno mínima para aceptar un apartado encontrado solo por significado. Depende del
# modelo de embeddings. Se ajusta con la variable SIMILITUD_MINIMA; `python ingest.py --probar`
# muestra la similitud de cada apartado para calibrarla.
# "local" se calibró el 2026-12-01 con el modelo real (README, "Búsqueda en el manual"): una
# pregunta ajena al manual llegó a 0.8332 y el apartado pertinente menos parecido a 0.8615.
# "gemini" sigue sin calibrar.
SIMILITUD_MINIMA = {"local": 0.85, "gemini": 0.70, "prueba": 0.30}

_funciones = {}
_colecciones = {}


def tipo_de_embeddings() -> str:
    tipo = os.getenv("EMBEDDINGS", "").strip().lower() or "local"
    if tipo not in SIMILITUD_MINIMA:
        raise ValueError(f"EMBEDDINGS debe ser local, gemini o prueba; llegó {tipo!r}")
    return tipo


def similitud_minima() -> float:
    valor = os.getenv("SIMILITUD_MINIMA", "").strip()
    return float(valor) if valor else SIMILITUD_MINIMA[tipo_de_embeddings()]


def _vector_de_prueba(texto, palabras, dimension=512) -> list:
    vector = [0.0] * dimension
    for palabra in palabras(texto):
        vector[int(hashlib.sha256(palabra.encode("utf-8")).hexdigest()[:8], 16) % dimension] += 1.0
    norma = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norma for v in vector]


def _funcion(tipo):
    """Función de embeddings del modelo configurado. Falla aquí si falta el modelo o la llave."""
    if tipo not in _funciones:
        from chromadb.utils import embedding_functions
        if tipo == "gemini":
            _funciones[tipo] = embedding_functions.GoogleGeminiEmbeddingFunction(
                model_name=EMBEDDINGS_GEMINI, dimension=768, api_key_env_var="GOOGLE_API_KEY")
        else:
            opciones = dict(model_name=EMBEDDINGS_LOCAL, device="cpu", normalize_embeddings=True)
            try:
                # Con el modelo ya descargado no se consulta a Hugging Face: carga más rápido y
                # funciona sin red.
                _funciones[tipo] = embedding_functions.SentenceTransformerEmbeddingFunction(
                    **opciones, local_files_only=True)
            except Exception:
                # Primera vez (o una versión que no admite la opción): lo descarga.
                _funciones[tipo] = embedding_functions.SentenceTransformerEmbeddingFunction(**opciones)
    return _funciones[tipo]


def incrustar(textos, palabras) -> list:
    """Embeddings de una lista de textos con el modelo configurado."""
    tipo = tipo_de_embeddings()
    if tipo == "prueba":
        return [_vector_de_prueba(texto, palabras) for texto in textos]
    return [[float(x) for x in vector] for vector in _funcion(tipo)(list(textos))]


def _cliente(tipo):
    import chromadb
    if tipo == "prueba":
        return chromadb.EphemeralClient()   # en memoria: las pruebas no escriben en disco
    return chromadb.PersistentClient(path=str(CARPETA_INDICE))


def coleccion(manual, palabras):
    """Colección de ChromaDB con un vector por apartado del manual.

    Una colección por tipo de embeddings: no se pueden mezclar vectores de modelos distintos.
    """
    tipo = tipo_de_embeddings()
    firma = hashlib.sha256((tipo + json.dumps(manual, ensure_ascii=False, sort_keys=True)).encode("utf-8")).hexdigest()[:16]
    if tipo in _colecciones and _colecciones[tipo][0] == firma:
        return _colecciones[tipo][1]
    if tipo != "prueba":
        _funcion(tipo)   # sin modelo de embeddings no se toca chroma_db/: no queda un índice a medias
    cliente = _cliente(tipo)
    nombre = f"manual_{tipo}"
    try:
        col = cliente.get_collection(nombre, embedding_function=None)
        if (col.metadata or {}).get("firma") != firma or col.count() != len(manual["fragmentos"]):
            cliente.delete_collection(nombre)   # cambió el manual: se indexa de nuevo
            col = None
    except Exception:
        col = None
    if col is None:
        col = cliente.create_collection(nombre, metadata={"firma": firma}, embedding_function=None,
                                        configuration={"hnsw": {"space": "cosine"}})
        fragmentos = manual["fragmentos"]
        textos = [f"{f['resumen']} {f.get('terminos', '')}".strip() for f in fragmentos]
        col.add(ids=[f["id"] for f in fragmentos], embeddings=incrustar(textos, palabras), documents=textos,
                metadatas=[{"procedimiento": int(f.get("procedimiento") or manual.get("procedimiento") or 0),
                            "seccion": str(f.get("seccion", ""))} for f in fragmentos])
    _colecciones[tipo] = (firma, col)
    return col


def cercanos(pregunta, manual, palabras, cuantos) -> list:
    """[(id del apartado, similitud coseno)] de los apartados más cercanos por significado."""
    col = coleccion(manual, palabras)
    r = col.query(query_embeddings=incrustar([pregunta], palabras), n_results=max(1, min(cuantos, col.count())))
    return [(i, round(1.0 - float(d), 4)) for i, d in zip(r["ids"][0], r["distances"][0])]
