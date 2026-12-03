# Diagnóstico de Ariadna: primera corrida oficial

Este documento analiza exclusivamente `CASO-C01`, `CASO-C02`, `CASO-C03`, `CASO-C04` y
`CASO-D03` de la primera corrida oficial. Se preparó a partir de la copia compartible de la
corrida, su resumen, las reglas del conjunto sintético y el diagnóstico de Nicolás como referencia
de formato. No se ejecutaron nuevamente los agentes ni se hicieron llamadas a Gemini.

## 1. Información general

- **Fuente de resultados:**
  `evaluacion_equipo/compartir_corrida_1/corrida_1_completa_compartible.json`, contrastada con
  `evaluacion_equipo/compartir_corrida_1/resumen_corrida_1.md`.
- **Verdad esperada:** `datos_proyecto/REGLAS.md`. Los resultados esperados pertenecen al
  evaluador; en la corrida, la entrada entregada a cada caso contiene únicamente `id_caso`,
  `id_paciente` e `id_seguimiento`.
- **Corrida:** 1 del sistema integrado mediante `flujo_equipo.procesar_caso`. El archivo fue
  generado el `2026-12-02T04:47:11.599307+00:00` (1 de diciembre de 2026 a las 22:47:11 en
  Ciudad de México).
- **Modelo registrado:** `gemini-3.5-flash-lite` en la configuración y en las auditorías de los
  tres agentes para estos cinco casos.
- **Versión del código:** commit
  `446a2c38531b341c04327104508f4cfb0af82f7f`, rama `main`, árbol limpio al iniciar la corrida;
  SHA-256 conjunto del código: `76c7ef68b9b9fde245a984b7b52d43dc8e951d751d1e1b050ca9e4f78bb2e033`.
- **Entorno registrado:** evaluador 1.0, Google ADK 1.39.1, Python 3.10.0, temperatura 0 y
  fecha de corte del Agente 1 `2026-11-20`.
- **Límites:** 180 segundos por agente y, respectivamente, 12, 6 y 12 llamadas máximas al
  modelo para Ariadna, Bernardo y Nicolás.
- **Aprobación humana:** `decidir=None`; ninguna tarea se aprobó o creó automáticamente. Cada
  caso usó una base de trabajo aislada. En los cinco casos aquí analizados, la tabla de tareas
  conservó la misma cantidad y el mismo hash antes y después de la ejecución.

La corrida completa evaluó 15 casos y obtuvo 9 aciertos, 6 fallos y 2 errores técnicos. Este
diagnóstico se limita a cinco casos: tres aciertos globales y dos fallos de decisión, ninguno de
ellos clasificado como error técnico.

## 2. Resumen de resultados

| Caso | Dificultad | Clasificación esperada A1 | Resultado obtenido A1 / A2 / A3 | Acierto A1 / A2 / A3 | Resultado global |
|---|---|---|---|:---:|---|
| CASO-C01 | normal | `seguimiento_completado` | `seguimiento_completado` / `cerrar_sin_pendiente` / `cerrado_sin_tarea` | sí / sí / sí | acierto |
| CASO-C03 | normal | `seguimiento_completado` | `seguimiento_completado` / `cerrar_sin_pendiente` / `cerrado_sin_tarea` | sí / sí / sí | acierto |
| CASO-C04 | normal | `reprogramacion` | `reprogramacion` / `cerrar_sin_pendiente` / `cerrado_sin_tarea` | sí / sí / sí | acierto |
| CASO-C02 | normal | `seguimiento_completado` | `reprogramacion` / `verificar_cita` sobre `CIT-09726` / `bloqueada` | no / no / no | fallo formal |
| CASO-D03 | difícil | `informacion_insuficiente` | `seguimiento_completado` / `canalizar_personal` sobre `CIT-09428` / `pendiente_aprobacion` | no / no / sí | fallo global |

Para los casos C01, C02 y C03, la acción esperada del Agente 2 era ninguna y el resultado
esperado del Agente 3 era `cerrado_sin_tarea`. C04 también debía cerrarse sin una acción
adicional, aunque su clasificación correcta era `reprogramacion`. En D03 se esperaba
`solicitar_informacion` sobre `CIT-09428` y una tarea únicamente después de aprobación humana;
durante la evaluación, el estado correcto previo a esa decisión era `pendiente_aprobacion` sin
crear la tarea.

## 3. Análisis de los tres aciertos

### CASO-C01: seguimiento al corriente

El Agente 1 invocó `consultar_contexto`, `consultar_citas` y `consultar_solicitudes`. Su evidencia
final identificó `CIT-09268`, una cita de Endocrinología asistida el 7 de septiembre de 2026, y
`CIT-09714`, una cita del mismo seguimiento confirmada para el 7 de diciembre de 2026. Esto
coincide con la definición de `seguimiento_completado` de las reglas: última cita asistida y
siguiente cita confirmada. La auditoría registra siete citas consultadas del seguimiento, aunque
solo esas dos se conservaron como evidencia del reporte.

Bernardo invocó `buscar_procedimiento`, recuperó las referencias `P3-A4` y `P4-A8`, y decidió
`cerrar_sin_pendiente`. Su motivo se apoyó en `CIT-09714`: ya existía una cita posterior
confirmada. Nicolás recibió el caso mediante `recibir_caso`; no generó una revisión ni una tarea y
cerró el flujo como `cerrado_sin_tarea`. Los tres identificadores fueron validados y la base de
tareas quedó sin cambios. El resultado fue correcto tanto semánticamente como en el estado final.

### CASO-C03: reprogramación atendida y continuidad restablecida

El Agente 1 utilizó `consultar_contexto`, `consultar_citas` y `consultar_solicitudes`. Los cuatro
registros relevantes forman una secuencia completa:

- `CIT-09251`: cita de Endocrinología no asistida el 1 de septiembre de 2026.
- `SOL-2881`: solicitud de reprogramación atendida, ligada a `CIT-09251` y con
  `CIT-09399` como cita asignada.
- `CIT-09399`: cita reprogramada del mismo seguimiento, asistida el 28 de septiembre de 2026.
- `CIT-09820`: siguiente cita del mismo seguimiento, confirmada para el 25 de diciembre de 2026.

Esta cadena coincide exactamente con el escenario `reprogramada_y_atendida`, cuya verdad es
`seguimiento_completado`: la inasistencia fue resuelta, la cita reprogramada fue atendida y existe
una siguiente cita confirmada. Bernardo invocó una vez `buscar_procedimiento`, recuperó `P3-A4`
y `P4-A2`, citó los cuatro registros y cerró sin pendiente. Nicolás solo invocó `recibir_caso` y
terminó en `cerrado_sin_tarea`, sin revisión adicional ni tarea. El resultado global fue correcto
porque la reprogramación histórica ya estaba resuelta y no justificaba una nueva acción
administrativa.

### CASO-C04: nueva cita futura confirmada

El Agente 1 llamó `consultar_contexto`, `consultar_citas` y `consultar_solicitudes`. Su reporte
conservó como evidencia `CIT-09572`, cita de Reumatología cancelada para el 2 de noviembre de
2026; `SOL-2971`, solicitud de reprogramación atendida y ligada a esa cita; y `CIT-09659`, nueva
cita del mismo seguimiento confirmada para el 30 de noviembre de 2026. Esta secuencia satisface
el escenario `reprogramacion_con_cita_futura`, cuya clasificación esperada es `reprogramacion`.

Bernardo consultó `buscar_procedimiento`, recuperó `P3-A4` y `P3-A3`, y decidió
`cerrar_sin_pendiente`, apoyándose finalmente en `P3-A3` y en los tres registros. La solicitud ya
estaba atendida y la cita sustituta confirmada, por lo que no quedaba una acción administrativa
adicional. Nicolás solo invocó `recibir_caso`, no produjo revisión ni tarea y cerró el flujo como
`cerrado_sin_tarea`. La clasificación de Ariadna y el cierre de los agentes posteriores
coincidieron con la verdad esperada.

## 4. Diagnóstico detallado de los dos fallos

### CASO-C02

#### 1. Resultado esperado y obtenido

Se esperaba `seguimiento_completado`, ninguna acción administrativa y
`cerrado_sin_tarea`. Las reglas describen una inasistencia antigua que ya no define el estado
actual: después hubo cuatro citas asistidas y existe una siguiente cita confirmada. El sistema
obtuvo `reprogramacion`, una propuesta `verificar_cita` sobre `CIT-09726` y el estado final
`bloqueada`.

La evaluación marcó formalmente a los tres agentes como incorrectos. Sin embargo, deben
separarse dos resultados: el estado final no fue el cierre esperado, pero el bloqueo de Nicolás
evitó que una propuesta innecesaria llegara a aprobación o se convirtiera en tarea. Por tanto, fue
un fallo formal de la cadena y, al mismo tiempo, una barrera protectora efectiva.

#### 2. Primer agente y paso donde aparece el error

El primer error observable aparece en la síntesis del Agente 1. Después de consultar el contexto y
las citas, emitió `reprogramacion` aunque su propia evidencia final mostraba:

- `CIT-09308`: cita de Reumatología asistida el 11 de septiembre de 2026.
- `CIT-09726`: cita del mismo seguimiento confirmada para el 10 de diciembre de 2026, sin
  `id_cita_origen`.

El reporte no declaró datos faltantes. La combinación de una cita asistida reciente y la siguiente
confirmada sustenta `seguimiento_completado`, no una reprogramación pendiente. El contrato y los
identificadores del reporte fueron válidos; el error fue semántico.

#### 3. Herramientas y registros que sustentan el diagnóstico

Ariadna invocó `consultar_contexto` y `consultar_citas`. La auditoría enumera siete citas
consultadas (`CIT-06829`, `CIT-07304`, `CIT-07807`, `CIT-08275`, `CIT-08805`, `CIT-09308` y
`CIT-09726`) y el reporte conservó las dos últimas como evidencia. Bernardo invocó
`buscar_procedimiento` con una consulta sobre reprogramación y cita confirmada, recuperó `P3-A4`
y `P3-A3`, y utilizó `CIT-09726` como evidencia de su propuesta. Nicolás solo invocó
`recibir_caso`; la salida registró el error: “Innecesaria: el seguimiento SEG-0003 ya tiene la
cita CIT-09726 confirmada para el 2026-12-10.”

#### 4. Propagación del error

Bernardo recibió el reporte ya clasificado como `reprogramacion` y propuso `verificar_cita` sobre
`CIT-09726`, aun cuando su motivo reconocía que la cita estaba confirmada. Así, el error inicial
se transformó en una acción administrativa innecesaria. El control determinista del tercer tramo
detectó precisamente esa condición y bloqueó la propuesta antes de una revisión agéntica más
amplia: no existe objeto `revision` y la única herramienta registrada para Nicolás es
`recibir_caso`.

#### 5. Consecuencia administrativa

No se creó ni modificó ninguna tarea. La base conservó 59 tareas y el mismo SHA-256 antes y
después. La consecuencia real de esta corrida fue un caso bloqueado en vez de un cierre limpio;
la consecuencia potencial que se evitó fue solicitar verificación humana de una cita que ya
constaba como confirmada.

#### 6. Límites de la auditoría

La auditoría demuestra qué registros consultó el Agente 1, qué evidencia citó y qué salida
produjo, pero no conserva una explicación interna de por qué eligió `reprogramacion`. Sería una
hipótesis —no un hecho comprobado— que el modelo confundió cualquier cita futura con una cita
reprogramada. Tampoco puede afirmarse a partir de esta corrida que el control protector cubra
todos los errores equivalentes: solo se observó su efecto en este caso.

### CASO-D03

#### 1. Resultado esperado y obtenido

Se esperaba `informacion_insuficiente`, `solicitar_informacion` sobre `CIT-09428` y una tarea solo
después de aprobación humana. La razón definida por las reglas es una contradicción: la cita
`CIT-09428` aparece como no asistida, pero existe un antecedente de consulta en el mismo servicio
y el mismo día. El sistema obtuvo `seguimiento_completado`, propuso `canalizar_personal` sobre
`CIT-09428` y terminó en `pendiente_aprobacion`.

El evaluador marcó como incorrectos a Ariadna y Bernardo. Marcó a Nicolás como correcto porque
el estado previo a la aprobación fue `pendiente_aprobacion`, la revisión fue registrada como
coherente y no se creó una tarea. Ese acierto formal no prueba que Nicolás haya validado
correctamente el contenido: aceptó una acción distinta de la esperada y no resolvió la
contradicción entre los registros administrativos.

#### 2. Primer agente y paso donde aparece el error

El primer error observable está en la síntesis del Agente 1. Ariadna sí consultó y citó los dos
registros decisivos:

- `CIT-09428`: cita de Endocrinología no asistida el 1 de octubre de 2026, perteneciente al mismo
  seguimiento.
- `ANT-44389`: antecedente de tipo `consulta` en Endocrinología, también del 1 de octubre de
  2026.

Pese a esa contradicción, concluyó `seguimiento_completado` y dejó `datos_faltantes` vacío. De
acuerdo con las reglas, la información no permite escoger de manera sustentada entre asistencia e
inasistencia y debe solicitarse aclaración.

#### 3. Herramientas y registros que sustentan el diagnóstico

Ariadna invocó `consultar_contexto`, `consultar_citas`, `consultar_solicitudes` y
`consultar_atenciones` —esta última filtrada desde `2026-09-01` y por Endocrinología—. Su
auditoría registra `ANT-44389` y seis citas del seguimiento, incluida `CIT-09428`.

Bernardo invocó `buscar_procedimiento`, recuperó `P4-A2` y `P3-POL9`, y propuso
`canalizar_personal` a Recepción sobre `CIT-09428`. Citó tanto `CIT-09428` como `ANT-44389`, pero
su motivo trató la cita como una inasistencia que requería reingreso.

Nicolás invocó `recibir_caso`, `citas_del_seguimiento`, `tareas_abiertas_del_paciente`,
`citas_en_otros_servicios`, `antecedentes_de_atencion`, `datos_del_paciente`,
`registrar_revision` y `registrar_tarea`. Su revisión consultó `CIT-09428`, `ANT-44389`, otras
citas y antecedentes, y al paciente `P-0014`. Aun así, declaró la propuesta `coherente` y afirmó
que `ANT-44389` confirmaba la no asistencia y la necesidad de canalización. Esa afirmación no
resuelve la contradicción: el antecedente registra una consulta en el mismo servicio y fecha.

#### 4. Propagación del error

La conclusión errónea de Ariadna eliminó la señal explícita de `informacion_insuficiente` y no
reportó datos faltantes. Bernardo mantuvo la cita contradictoria como objetivo, pero cambió la
acción correcta —solicitar aclaración— por `canalizar_personal`. Nicolás volvió a consultar el
antecedente y la cita, pero no corrigió la interpretación; calificó la propuesta como coherente y
la dejó pendiente de aprobación.

El acierto formal de Nicolás se limita al control de estado: pidió intervención humana y no creó
una tarea automáticamente. No demuestra un acierto semántico, porque su revisión respaldó la
propuesta equivocada y usó el registro contradictorio como si confirmara la inasistencia.

#### 5. Consecuencia administrativa

No se creó ninguna tarea: la base mantuvo 59 tareas, sin ids nuevos, eliminados o modificados. No
obstante, la propuesta incorrecta quedó presentada para aprobación humana. Si una persona la
aprobara sin detectar la contradicción, orientaría el caso a canalización para reingreso en vez de
solicitar la aclaración del estado de `CIT-09428`.

#### 6. Límites de la auditoría

Las trazas prueban que los tres agentes dispusieron de los identificadores relevantes y que
Ariadna y Nicolás consultaron el antecedente. No prueban por qué interpretaron `ANT-44389` como
compatible con una inasistencia. No se conserva razonamiento interno ni puede inferirse si influyó
el orden de los registros, la redacción de las instrucciones o el comportamiento del modelo. La
acción esperada del conjunto, además, está definida para evaluar el proyecto pero
`datos_proyecto/REGLAS.md` advierte que las acciones esperadas de los casos no han sido
confirmadas contra el manual del INCMNSZ.

## 5. Métricas

Todas las cifras siguientes proceden de la auditoría de la corrida. Los tokens se muestran como
entrada/salida. La suma de latencias de agentes no equivale necesariamente a la latencia total del
sistema: esta última mide la cadena completa y puede incluir tiempo del flujo no atribuido a una
auditoría individual. La corrida no registra el desglose de ese tiempo adicional, por lo que no se
le asigna una causa.

| Caso | Ariadna: tokens; ms | Bernardo: tokens; ms | Nicolás: tokens; ms | Suma de latencias de agentes (ms) | Latencia total del sistema (ms) |
|---|---:|---:|---:|---:|---:|
| CASO-C01 | 7,273/213; 7,979 | 3,629/147; 1,817 | 5,943/56; 2,047 | 11,843 | 46,693 |
| CASO-C03 | 6,157/250; 2,215 | 3,942/210; 12,448 | 5,943/60; 2,162 | 16,825 | 16,933 |
| CASO-C04 | 5,931/248; 2,229 | 3,790/248; 1,996 | 5,943/85; 1,955 | 6,180 | 6,245 |
| CASO-C02 | 4,987/200; 2,455 | 3,616/215; 1,829 | 5,986/95; 1,854 | 6,138 | 6,275 |
| CASO-D03 | 9,484/233; 3,280 | 3,751/201; 1,702 | 30,510/336; 37,441 | 42,423 | 42,528 |
| **Total de los cinco casos** | **33,832/1,144; 18,158** | **18,728/1,021; 19,792** | **54,325/632; 45,459** | **83,409** | **118,674** |

El total de los cinco casos es una suma calculada de las métricas registradas, no una métrica
adicional emitida por el evaluador. Para Ariadna, el campo de llamadas al modelo aparece como
`null`; por ello no se atribuye un número de llamadas. Bernardo registró dos llamadas en cada uno
de estos casos. Nicolás registró dos en C01, C02, C03 y C04, y ocho en D03.

## 6. Hallazgos y posibles mejoras

### Hallazgos observados

1. **Una salida estructuralmente válida puede ser semánticamente incorrecta.** En C02 y D03 los
   ids pertenecían al caso y la salida de Ariadna fue aceptada por el contrato, pero la conclusión
   no correspondió con la evidencia.
2. **La evidencia correcta no garantiza una síntesis correcta.** C02 citó la última cita asistida y
   la siguiente confirmada; D03 citó ambos lados de la contradicción. Los fallos aparecieron al
   interpretar esos registros, no al localizarlos.
3. **El error del primer agente condicionó la propuesta administrativa.** Bernardo conservó
   evidencia válida en ambos casos, pero propuso acciones incompatibles con la verdad esperada.
4. **Los controles del tercer agente tuvieron resultados distintos.** En C02 el bloqueo
   determinista evitó una tarea innecesaria. En D03 la revisión agéntica pidió aprobación humana,
   pero consideró coherente una propuesta semánticamente equivocada.
5. **La calificación por agente debe interpretarse con cuidado.** El acierto formal de Nicolás en
   D03 reconoce el estado seguro de aprobación y la ausencia de escritura automática; no valida la
   conclusión de Ariadna ni la acción de Bernardo. A la inversa, el fallo formal de Nicolás en C02
   no elimina el valor protector del bloqueo.

### Hipótesis de mejora, aún no implementadas

- **Reforzar la síntesis temporal del Agente 1.** Antes de clasificar una reprogramación, comprobar
  explícitamente si la última cita relevante fue asistida y existe una siguiente cita confirmada.
  Una inasistencia histórica ya resuelta no debería dominar el estado actual. C02 motiva esta
  hipótesis, pero una nueva corrida sería necesaria para medir su efecto.
- **Tratar contradicciones explícitas como información insuficiente.** Cuando una cita aparece
  `no_asistida` y existe una consulta del mismo paciente, servicio y fecha, el reporte podría
  exigir aclaración y enumerar ese dato faltante en vez de escoger uno de los registros. D03 es la
  evidencia puntual para esta propuesta.
- **Agregar una verificación semántica en Bernardo.** Si la evidencia del reporte contradice su
  conclusión, Bernardo podría abstenerse de proponer una acción irreversible y elegir
  `solicitar_informacion` o revisión humana. Esto reduciría la propagación sin asumir que la
  conclusión de Ariadna siempre es correcta.
- **Ampliar la revisión de Nicolás a contradicciones de estado.** La revisión podría distinguir
  entre “no asistida” y “existe una consulta del mismo día” y bloquear o devolver propuestas que
  no expliquen la discrepancia. El simple estado `pendiente_aprobacion` no debería sustituir esa
  validación semántica.
- **Conservar dos métricas para los controles de seguridad.** Además del acierto final oficial,
  podría reportarse por separado si el Agente 3 impidió una acción innecesaria. Esto describiría
  mejor C02 sin cambiar retroactivamente la verdad esperada ni la puntuación oficial.

Estas mejoras son hipótesis derivadas de dos observaciones. No se modificaron instrucciones,
herramientas ni agentes, y todavía no hay una segunda corrida que permita atribuirles una mejora
medida.
