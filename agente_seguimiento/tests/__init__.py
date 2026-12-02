"""Pruebas locales del Agente 1."""

import os

# La prueba de integracion con Bernardo usa su busqueda en el manual. Con vectores deterministas
# no descarga modelos de embeddings, no usa la API y no escribe el indice en disco.
os.environ.setdefault("EMBEDDINGS", "prueba")
