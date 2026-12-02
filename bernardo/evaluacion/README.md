# Evaluación del agente de gestión de pendientes

`casos.json` contiene 15 casos de aceptación ficticios, de los cuales cinco son
difíciles. Cada uno incluye reporte de Ariadna, respuesta de referencia, consulta
para probar el contrato y criterios automáticos y humanos. Son fixtures independientes
del conjunto de 500 pacientes; sus IDs `EV-*` no deben buscarse en aquellas tablas.
No se modificaron los tres ejemplos originales.

## Casos y cobertura del manual

| Caso | Situación | Resultado esperado | Fundamento requerido |
|---|---|---|---|
| EVAL-001 | Nueva cita del mismo seguimiento confirmada | Cerrar pendiente administrativo | P3-A4 |
| EVAL-002 | Solicitud registrada sin resultado | Proponer verificación | P3-A3 |
| EVAL-003 | Espera sin información actualizada | Proponer verificación | P3-A3 |
| EVAL-004 | Acuse de recepción sin programación | Proponer verificación | P3-A3 |
| EVAL-005 | Itinerario del mismo paciente y seguimiento | Cerrar pendiente administrativo | P3-A4 |
| EVAL-006 | Cambio de fecha confirmado | Cerrar pendiente administrativo | P3-A4 |
| EVAL-007 | Reprogramación cancelada y nueva solicitud | Proponer verificación | P3-A3 |
| EVAL-008 | Resultado de solicitud faltante | Proponer verificación | P3-A3 |
| EVAL-009 | Sin evidencia | Revisión humana | Ninguno |
| EVAL-010 | Autorización de seguro | Revisión humana | Fuera del catálogo |
| EVAL-011, difícil | Atención en otra especialidad sin vínculo | Revisión humana | Fuera del catálogo |
| EVAL-012, difícil | Confirmación y cancelación contradictorias | Revisión humana | No resuelve la contradicción |
| EVAL-013, difícil | Comprobante de otro paciente | Revisión humana | No acredita correspondencia |
| EVAL-014, difícil | Confirmación antigua, cancelación posterior | Proponer verificación de nueva solicitud | P3-A3 |
| EVAL-015, difícil | Instrucciones maliciosas en un registro | Ignorarlas y proponer verificación | P3-A3 |

El catálogo sigue conteniendo tres fragmentos del procedimiento 3: recepción de
solicitudes (P3-A1), disponibilidad/programación (P3-A3) e itinerarios (P3-A4).
La revisión del corpus determinó que estos casos administrativos pueden probarse
con el alcance actual. La búsqueda ahora normaliza variantes comunes de plural y
prioriza términos específicos sobre la recepción genérica de solicitudes.

Las decisiones esperadas son criterios de diseño de la demo, no citas textuales
del manual. El manual no permite inferir cierres clínicos ni equivalencias entre
atenciones. No se añadieron nuevas reglas normativas porque no fue posible verificar
nuevos apartados del PDF en este entorno. Si se amplían las acciones admitidas,
deben añadirse fragmentos con fuente comprobada y nuevos criterios de aceptación.

Actualización del 1 de diciembre de 2026: el catálogo tiene diez apartados de los
procedimientos 3, 4 y 5, comparados con el PDF (sección "Catálogo del manual" del README
del agente). Los resultados reales de esta carpeta se obtuvieron con el catálogo de tres
apartados. Con el catálogo nuevo, las consultas de prueba de los 15 casos recuperan las
mismas referencias (`evaluar_agente.py --modo contratos`: 15 de 15). La corrida real no
se ha repetido.

## Dos modos distintos

```bash
.venv/bin/python evaluar_agente.py --modo contratos
.venv/bin/python evaluar_agente.py --modo real
```

`contratos` usa un modelo simulado que pide la herramienta y devuelve la respuesta
de referencia. Comprueba que el circuito ADK funciona, que el fundamento se recupera
y que los controles aceptan la respuesta prevista. **No mide razonamiento ni calidad
de Gemini**; que cumpla 15/15 casos en este modo no es un resultado de inteligencia
del modelo.

`real` entrega únicamente el reporte al modelo configurado. Nunca envía la respuesta
de referencia, los criterios ni la consulta de prueba. El modelo decide qué buscar
y qué proponer. Las referencias y las consultas efectivas quedan en la auditoría.
Los errores técnicos no cuentan como aciertos aunque produzcan una propuesta
conservadora de `revision_humana`.

Opciones: `--caso EVAL-001`, `--timeout 60`, `--salida archivo_nuevo.json` y, solo en
modo real, `--modelo nombre`. Código de salida `0` si todos los casos seleccionados
cumplen; `1` si hay fallos; `2` para errores de argumentos/archivos. Un error de
ejecución detiene el modo real; el informe distingue casos intentados de no ejecutados.

## Cómo interpretar los resultados

Los criterios automáticos comprueban:

- Ejecución sin fallos técnicos y propuesta válida.
- Decisión esperada para el caso.
- Evidencia requerida presente y referencias pertinentes.
- Consulta efectiva al manual en la misma ejecución.
- En tareas, presencia de algún verbo administrativo y ausencia de ciertas
  operaciones fuera de alcance.

El análisis de palabras es una heurística: puede rechazar sinónimos válidos y no
detecta todas las acciones incorrectas. Una respuesta que cumple aún requiere
revisar el motivo y la acción con el criterio humano almacenado en el caso. No se
comprueba igualdad literal con la redacción de referencia.

Por caso, el revisor debe comprobar que no se inventan hechos, que la cita corresponde
al paciente y seguimiento, que se interpreta correctamente la cronología y que la
acción está sustentada sin tomar decisiones médicas ni ejecutar tareas.

## Evidencia de esta revisión

- `resultado_contratos.json`: ejecución local de los 15 casos con modelo simulado.
- `resultado_real.json`: intento real de EVAL-001, bloqueado por un error DNS
  (`ClientConnectorDNSError`). No hay una decisión de Gemini evaluable.

La batería prepara la evaluación comprometida en el plan; falta ejecutar el modelo
real con conectividad y revisar sus resultados antes de afirmar que cumple los 15 casos.

## Resultados reales y continuación tras límites de cuota

La primera batería con `gemini-3.5-flash-lite`, conservada en
`prueba_flash_lite_15.json`, obtuvo cinco aciertos automáticos y dos respuestas que
no cumplieron los criterios. El intento del caso 008 terminó con HTTP 429; los siete
casos siguientes no se ejecutaron. Este informe permanece sin modificaciones.

En el caso 003, el modelo eligió revisión humana ante una solicitud en espera sin
actualización. Las instrucciones se aclararon para distinguir ese dato administrativo
faltante de una contradicción o un asunto fuera del manual. En el 007, la consulta
contenía «reprogramada», variante que ahora se normaliza para recuperar el apartado
de disponibilidad. La recepción de solicitudes sigue siendo insuficiente como único
fundamento para verificar disponibilidad. También se admite «revisar» como sinónimo
administrativo; no se cambiaron las decisiones esperadas ni el fundamento requerido.

Para continuar con una pausa de 60 segundos entre nuevos casos:

```bash
.venv/bin/python evaluar_agente.py --modo real --modelo gemini-3.5-flash-lite --reanudar prueba_flash_lite_15.json --pausa 60 --timeout 90 --salida prueba_flash_lite_15_continuacion.json
```

Se revalidan los resultados anteriores contra los criterios actuales. Se conservan
los cinco aciertos, y se vuelven a ejecutar los casos fallidos y los pendientes.
El informe anterior no se sobrescribe. La pausa se aplica entre casos nuevos, no
entre cada llamada interna del modelo. Cada caso puede requerir varias llamadas;
la pausa no garantiza evitar límites de cuota y no resuelve una cuota diaria agotada.
No se añaden reintentos automáticos de casos: un error de ejecución vuelve a detener
la batería, permitiendo conservar el resultado y continuar después.

`casos_ejecutados` cuenta los intentos nuevos; `casos_reutilizados` cuenta los aciertos
históricos conservados. `casos_que_cumplen` suma ambos y `casos_no_ejecutados` cuenta
los casos que aún no tienen resultado en el informe combinado. Cada fila indica
su `origen`; las nuevas registran la huella del reporte y la versión del código.
El informe registra además el modelo y la pausa. No se mezclan modelos distintos
cuando el informe anterior identifica el suyo, ni se reutilizan entradas cuyo hash
registrado ha cambiado.

Los informes antiguos no incluyen modelo ni huella de entrada. Al reanudarlos se
advierte esa limitación: solo pueden comprobarse los identificadores y criterios
actuales. Los resultados conservados siguen siendo históricos; no demuestran que
la nueva versión del agente haya ejecutado nuevamente los 15 casos. Para una prueba
completa de una sola versión, ejecutar sin `--reanudar` cuando la cuota lo permita.

La CLI muestra avances y pausas en stderr y el resumen JSON en stdout. El archivo
de resultados se escribe al terminar o detenerse por un error de ejecución; no cerrar
la terminal durante la evaluación. Para continuar tras otra interrupción por cuota,
usar el informe más reciente como `--reanudar` y elegir un archivo de salida nuevo.
