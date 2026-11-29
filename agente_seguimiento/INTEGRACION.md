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

No es compatible hoy. Hace falta acordar y probar, como minimo:

| Bernardo | Nicolas | Decision pendiente |
|---|---|---|
| `cerrar_sin_pendiente` | `cerrar_sin_tarea` | Unificar enum. |
| `accion_propuesta` texto | `accion` enum | Mapear acciones permitidas. |
| evidencia como ids | evidencia `{tipo,id}` | Conservar el tipo del registro. |
| sin `registro_objetivo` | obligatorio al proponer | Bernardo debe elegirlo o un adaptador validado. |
| `referencias` lista | `referencia_manual` objeto | Definir estructura comun. |

No se implemento un mapeo automatico porque elegir `registro_objetivo` o convertir una accion libre
en un enum cambia el significado de la propuesta y requiere acuerdo del equipo.
