# Cambio controlado de la segunda corrida: objetivo de `canalizar_personal`

Fecha de decisión: 2 de diciembre de 2026. Estado: **implementado y evaluado en la segunda corrida
oficial**.

## Motivo

En una prueba exploratoria, C07 y C08 recibieron la acción administrativa correcta, pero Bernardo
usó el seguimiento como `registro_objetivo` aunque la evidencia incluía citas no asistidas concretas.
El diagnóstico y sus auditorías están en
[`diagnostico_bernardo_c05_c09_2026-12-02.md`](diagnostico_bernardo_c05_c09_2026-12-02.md).

## Única modificación deliberada al código ejecutable

Se añadió una regla a la instrucción de integración v2 de
`bernardo/gestion_pendientes/agent.py`: si `canalizar_personal` se debe a una o más citas no
asistidas del mismo seguimiento, el objetivo debe ser la cita no asistida más reciente según la
fecha explícita y esa cita debe aparecer en la evidencia. El seguimiento queda como objetivo cuando
no existe un registro concreto; ante ambigüedad, corresponde revisión humana.

No se cambió el contrato v2, el validador, el catálogo, las herramientas, la orquestación ni el
código de Ariadna o Nicolás para esta intervención. El contrato ya verificaba tipo, identificador y
pertenencia del objetivo a la evidencia.

## Verificación exploratoria previa

Con `gemini-3.5-flash-lite`, temperatura 0, 180 segundos por agente, base aislada y `decidir=None`,
se repitieron C07 y C08. Ambos pasaron: Bernardo eligió `CIT-08868` para C07 y `CIT-09147` para C08;
Nicolás dejó las propuestas pendientes de aprobación y no se crearon tareas. La evidencia está en
[`candidato_objetivo_c07_c08_2026-12-02.json`](candidato_objetivo_c07_c08_2026-12-02.json).

También se documentaron 126 pruebas locales de Bernardo (8 omitidas), 28 de Ariadna, 71 de Nicolás
y 39 del flujo integrado antes de la segunda corrida.

## Resultado oficial

La corrida 2 repitió la misma selección de 15 casos y obtuvo **8/15 aciertos**, frente a **9/15** en
la corrida 1. La comparación oficial observó:

- mejoras globales en C08 y D02;
- retrocesos globales en C01, C03 y C04;
- diez casos sin cambio de acierto global.

Los resultados completos y la tabla por caso están en
[`compartir_corrida_2/`](compartir_corrida_2/) y
[`compartir_corrida_2/comparacion_oficial.md`](compartir_corrida_2/comparacion_oficial.md). El
resultado menor no se oculta: la hipótesis de mejora localizada no aumentó el total observado.

## Límite de la conclusión

La prueba exploratoria 2/2 mostró que la instrucción podía orientar el campo objetivo en esas
ejecuciones, pero no garantizaba una mejora global. Además,
[`AUDITORIA_LINEA_BASE.md`](AUDITORIA_LINEA_BASE.md) comprobó que las huellas de código registradas
por la corrida 1 no coinciden con el commit declarado. También hubo diferencias documentadas en el
modo de búsqueda del manual entre algunas ejecuciones.

Por ello:

1. sí puede afirmarse que esta instrucción fue el único cambio deliberado en código ejecutable de
   los agentes para la segunda corrida;
2. sí puede compararse qué salidas se observaron sobre la misma selección y configuración declarada;
3. no puede afirmarse que todas las diferencias entre 9/15 y 8/15 hayan sido causadas por la regla;
4. no debe presentarse C01, C03 o C04 como una regresión causal del cambio sin evidencia adicional.
