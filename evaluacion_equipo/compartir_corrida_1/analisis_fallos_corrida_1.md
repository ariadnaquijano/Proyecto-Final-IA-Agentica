# Análisis de los seis fallos de la corrida 1

Fuente verificada por SHA-256: `5a9fd94c15535d617fa0a59f42d098e2986d403245e80134aaaed56afe3da780`.

La atribución indica el primer punto donde el resultado se apartó de lo esperado. Un agente
posterior puede haber actuado de forma consistente con una entrada equivocada; eso no convierte
su decisión en la causa inicial.

## Decisiones incorrectas

### CASO-C02 - origen principal: Ariadna

Se esperaba `seguimiento_completado`, pero Ariadna concluyó `reprogramacion` aunque su evidencia
incluía una cita asistida y una cita futura confirmada del mismo seguimiento. Bernardo propagó
esa interpretación y propuso verificar la cita confirmada. Nicolás detectó determinísticamente
que la tarea era innecesaria y bloqueó la propuesta; este bloqueo fue protector, pero no era el
cierre esperado.

### CASO-C08 - origen principal: Bernardo

Ariadna concluyó correctamente `posible_interrupcion` y Bernardo eligió la acción correcta
`canalizar_personal`, pero seleccionó como objetivo el seguimiento `SEG-0013` en lugar de la
cita esperada `CIT-09147`. Nicolás consideró coherente la propuesta y la dejó pendiente de
aprobación. Formalmente A1 y A3 acertaron; el fallo comparado está en el objetivo elegido por A2.

### CASO-D02 - origen principal: Bernardo

Ariadna distinguió correctamente que las citas de otro servicio no resolvían el seguimiento.
Bernardo propuso `verificar_cita` sobre `CIT-09035`, mientras la respuesta esperada era
`canalizar_personal` sobre esa cita. Nicolás dejó la propuesta en aprobación pendiente; el desvío
se produjo al elegir la acción administrativa en A2.

### CASO-D03 - origen principal: Ariadna; propagado por Bernardo

Los registros eran contradictorios: la cita figuraba como no asistida, pero existía una atención
del mismo servicio el mismo día. Se esperaba `informacion_insuficiente`; Ariadna concluyó
`seguimiento_completado`. Bernardo después propuso `canalizar_personal` en vez de
`solicitar_informacion`. Nicolás dejó la propuesta pendiente y no corrigió la contradicción, aunque
su estado formal sí coincide con el resultado esperado de A3.

## Errores técnicos

### CASO-C09 - origen técnico: Bernardo; también hubo error semántico en Ariadna

Ariadna clasificó `posible_interrupcion` en vez de `informacion_insuficiente` para una cita pasada
que seguía confirmada sin resultado. Bernardo terminó en `revision_tecnica`: su salida original no
incluyó los campos obligatorios del contrato v2 (`accion`, `area_destino`, `registro_objetivo`).
El control de salida la rechazó y Nicolás no intervino. Se cuenta como error técnico por la ruptura
del contrato, independientemente del error previo de A1.

### CASO-C10 - origen técnico: Bernardo; también hubo error semántico en Ariadna

Ariadna concluyó `reprogramacion` en vez de `informacion_insuficiente` pese a que la solicitud
figuraba atendida sin cita asignada. Bernardo realizó seis búsquedas y agotó su límite de llamadas
sin producir propuesta, por lo que la cadena terminó en `error_ejecucion` y Nicolás no intervino.

## Lectura conjunta

- Cuatro fallos son decisiones incorrectas: C02, C08, D02 y D03.
- Dos son errores técnicos de Bernardo: C09 por contrato v2 y C10 por límite de llamadas.
- Ariadna fue el primer desvío en C02, C09, C10 y D03.
- Bernardo fue el primer desvío en C08 y D02, y produjo los dos errores técnicos.
- Nicolás bloqueó correctamente una tarea innecesaria en C02, pero aceptó formalmente las
  propuestas desviadas de C08, D02 y D03. La métrica actual de A3 evalúa su estado final, no si
  corrigió la acción o el objetivo equivocados de A2.
