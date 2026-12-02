# Cambio candidato: objetivo de `canalizar_personal`

Fecha: 2026-12-02. Estado: **propuesta para acuerdo del equipo**, no cambio oficial de la segunda corrida.

## Motivo

En la prueba exploratoria anterior, C07 y C08 recibieron la acción administrativa correcta, pero Bernardo puso como `registro_objetivo` el seguimiento. La evidencia de Ariadna contenía las citas no asistidas concretas. El resultado y las auditorías están en `diagnostico_bernardo_c05_c09_2026-12-02.md`.

## Modificación preparada

Se añadió una sola regla a la instrucción de integración v2 de `bernardo/gestion_pendientes/agent.py`: si `canalizar_personal` se debe a citas no asistidas del mismo seguimiento, el objetivo debe ser la cita no asistida más reciente según la fecha explícita. La cita debe aparecer en la evidencia. El seguimiento queda como objetivo solo cuando no hay un registro concreto; ante ambigüedad, se escala a revisión humana.

No se cambió el validador, el catálogo, las herramientas, la orquestación ni el código de Ariadna o Nicolás. La regla apunta a la decisión semántica observada; el contrato existente ya verificaba tipo, identificador y pertenencia a la evidencia.

## Verificación exploratoria

Con `gemini-3.5-flash-lite`, temperatura 0, 180 segundos por agente, base aislada y `decidir=None`, se ejecutaron de nuevo C07 y C08. **Ambos pasaron**: Bernardo eligió `CIT-08868` para C07 y `CIT-09147` para C08. Nicolás dejó ambas propuestas pendientes de aprobación; no se crearon tareas. La evidencia completa está en [`candidato_objetivo_c07_c08_2026-12-02.json`](candidato_objetivo_c07_c08_2026-12-02.json).

También pasaron las pruebas locales de los tres agentes y del flujo integrado: 126 de Bernardo (8 omitidas), 28 de Ariadna, 71 de Nicolás y 39 del equipo.

## Límite de la conclusión

Es una prueba de dos casos, no la segunda corrida de 15. El entorno local usó búsqueda por términos porque faltan las dependencias del índice semántico; la primera corrida registró búsqueda híbrida. Además, las huellas de código de la primera corrida no coinciden con el commit que declara. Ver `AUDITORIA_LINEA_BASE.md`. Por eso el 2/2 demuestra que el candidato funcionó en esta ejecución, pero no permite atribuir una mejora oficial antes/después.

Para la segunda corrida, el equipo debe primero resolver la línea base, acordar este único cambio (o escoger otro), fijar el entorno y ejecutar los mismos 15 casos.
