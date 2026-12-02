# Prueba exploratoria de los casos de Bernardo (C05–C09)

Fecha: 2026-12-02. Código: `a0a066d` (`main`). Modelo de los tres agentes: `gemini-3.5-flash-lite`; temperatura 0; límite de 180 segundos por agente. Cada caso usó una copia aislada de la base y `decidir=None`, sin aprobación automática. Este ejercicio de cinco casos **no es la segunda corrida oficial** de 15 casos.

Resultados completos para el equipo: [`diagnostico_bernardo_c05_c09_2026-12-02.json`](diagnostico_bernardo_c05_c09_2026-12-02.json). Pruebas locales del evaluador: `bernardo/.venv/bin/python -m unittest discover -s pruebas_equipo -p 'test_*.py'`: **39/39 pasaron**.

| Caso | Primera corrida | Nueva prueba | Hallazgo |
| --- | --- | --- | --- |
| C05 | Acierto | Acierto | Los tres agentes cumplieron; `verificar_cita` sobre `SOL-2955`. |
| C06 | Acierto | Acierto | Los tres agentes cumplieron; `verificar_cita` sobre `SOL-2975`. |
| C07 | Acierto | Fallo | Bernardo propuso `canalizar_personal` sobre `SEG-0007`; se esperaba la cita `CIT-08868`. |
| C08 | Fallo | Fallo | Bernardo volvió a proponer `canalizar_personal` sobre `SEG-0013`; se esperaba la cita `CIT-09147`. |
| C09 | Fallo | Fallo | Ariadna concluyó `posible_interrupcion` en vez de `informacion_insuficiente`; Bernardo propuso `revision_humana` en vez de `solicitar_informacion` sobre `CIT-09482`. |

## Evidencia y primer desvío

- **C05 y C06:** Ariadna concluyó `reprogramacion`. Bernardo eligió las solicitudes esperadas y Nicolás dejó cada tarea pendiente de aprobación. Ninguno de los tres reportó error.
- **C07:** el reporte de Ariadna citó la cita no asistida `CIT-08868`; Bernardo la citó en su evidencia y eligió la acción esperada, pero puso `registro_objetivo={tipo: seguimiento, id: SEG-0007}`. El primer desvío fue la selección del objetivo en Bernardo. Nicolás consideró coherente la propuesta y pidió aprobación. Su acierto formal evalúa el estado de revisión, no corrige el objetivo equivocado.
- **C08:** Ariadna citó dos citas no asistidas, `CIT-08635` y `CIT-09147`. Bernardo las citó también y eligió la acción esperada, pero volvió a poner como objetivo el seguimiento (`SEG-0013`). Nicolás dejó la propuesta pendiente de aprobación. Es el mismo patrón de C07: el agente usa una cita como evidencia, pero dirige la operación al seguimiento.
- **C09:** Ariadna citó `CIT-09482`, una cita pasada que seguía confirmada, y clasificó el caso como posible interrupción. Ese fue el primer desvío semántico. Bernardo consultó el manual cuatro veces buscando fundamentos para verificar la cita y propuso `revision_humana`, sin acción ni registro objetivo. La salida v2 fue **aceptada** esta vez; desapareció el error técnico de campos faltantes de la primera corrida, pero el resultado esperado sigue sin alcanzarse. Nicolás terminó en `revision_humana`.

En los cinco casos, el evaluador confirmó que la tabla `tareas` no cambió y no se creó ninguna tarea. La búsqueda del manual operó en modo `terminos` porque el índice semántico no estuvo disponible (`ModuleNotFoundError`).

## Lectura para la reunión

El patrón más claro para estudiar es la **selección del registro objetivo**: C07 y C08 eligieron el seguimiento aun cuando la cita pertinente estaba en la evidencia. C09 requiere separar la clasificación inicial de Ariadna de la decisión posterior de Bernardo. Una posible mejora controlada sería precisar en el agente de Bernardo cómo elegir el registro objetivo para `canalizar_personal`, pero el equipo debe decidir el único cambio antes de la segunda corrida.

La primera corrida **declara** el commit `446a2c3`, pero las huellas de sus 15 archivos no coinciden con ese commit ([auditoría de línea base](AUDITORIA_LINEA_BASE.md)). Esta prueba usó `a0a066d` y búsqueda por términos, mientras la primera corrida usó búsqueda híbrida. Por eso la diferencia de C07 y la desaparición del error técnico de C09 **no pueden atribuirse a una sola causa**. Esta prueba sirve para diagnosticar el estado actual, no para medir el efecto de una modificación controlada.
