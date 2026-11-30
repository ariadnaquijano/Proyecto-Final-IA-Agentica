# Integracion del Agente 1

La salida valida se entrega sin conversion a
`gestion_pendientes.servicio.procesar_reporte`. El adaptador esta en `integracion.py` y solo llama a
Bernardo cuando Ariadna termina con `estado == "ok"`.

```python
resultado = await investigar_y_entregar_a_bernardo(
    {"id_caso": "CASO-C05", "id_paciente": "P-0004", "id_seguimiento": "SEG-0004"}
)
```

El resultado contiene dos sobres: `ariadna` y `bernardo`. Si el primer agente falla o su salida se
rechaza, `bernardo` es `null`.

## Contrato Ariadna a Bernardo

Se usa directamente `bernardo/contratos/v1/reporte.schema.json`. El callback verifica que los tres
ids coincidan con la entrada, que no se repita evidencia y que cada id haya sido consultado. Los
detalles se derivan de SQLite.

## Frontera Bernardo a Nicolas

Nicolas ya incluye `revision/adaptador.py`: traduce decisiones, evidencia y referencias.
Los tres módulos fijan Google ADK 1.39.1 y ambos agentes nuevos leen `datos_proyecto.zip`.

El contrato original de Bernardo no especifica `accion` ni `registro_objetivo` estructurados.
Una propuesta de tarea sin estos campos devuelve `no_revisable`: el integrador debe resolver
explícitamente ambos datos antes de enviarla. No se infiere una acción del texto libre.
Los cierres y las solicitudes de revisión humana no requieren ese mapeo.

El ejecutor completo es `ejecutar_equipo.py` en la raíz. Usa el contrato 2.0 de Bernardo,
que elige y valida acción y objetivo. Está probado localmente con los tres Runners; falta
la evaluación integrada con los modelos reales. Ver el README raíz.
No mezclar los identificadores del conjunto JSON de Bernardo con los de SQLite.
