# Changelog

## 2026-11-28

- Se implemento el Agente 1 de Ariadna con Google ADK 1.39.1.
- Se agregaron herramientas de solo lectura para pacientes, seguimientos, citas, solicitudes y
  antecedentes sobre la base sintetica existente.
- Se agregaron validacion de evidencia, servicio asincrono, adaptador a Bernardo, CLI, evaluador de
  15 casos y 12 pruebas locales.
- Se documentaron los conflictos de version y contrato con el Agente 3 sin modificar codigo ajeno.

## Correcciones de revisión e integración

- Aprobación estrictamente booleana en el servicio y el núcleo de Nicolás.
- Base de revisión aislada por sesión, sin modificar variables globales.
- Eliminadas las acciones y objetivos supuestos por el adaptador: tareas sin mapeo explícito devuelven `no_revisable`.
- Prueba de configuración de Ariadna independiente del archivo `.env` personal.
- Documentación de compatibilidad actualizada y regresiones de concurrencia y aprobación.

## Conexión de los tres agentes

- Ejecutor secuencial `ejecutar_equipo.py` y función `flujo_equipo.procesar_caso`.
- Contrato estructurado v2 optativo de Bernardo, compatible con el adaptador de Nicolás.
- Base de trabajo compartida, parada ante errores y aprobación humana explícita.
- Pruebas del recorrido ADK completo con modelos simulados y documentación de uso.

## 2026-12-01: robustez antes de la primera evaluación

Estos cambios son anteriores a la primera corrida de evaluación. Ninguno es "el cambio" entre
las dos corridas que pide el proyecto.

Agente 1 (Ariadna):
- Acepta el reporte dentro de un único bloque Markdown completo; antes lo rechazaba y la cadena
  se detenía (`_sin_bloque_markdown` en `agente_seguimiento/agent.py`).
- El modelo se crea con reintentos ante 429 y 503, y el valor por defecto es `gemini-3.5-flash-lite`.
- `evaluar_agente1.py` cuenta como acierto que el agente se niegue en el caso que debe rechazar.

Agente 2 (Bernardo):
- Búsqueda híbrida en el manual: términos y embeddings en ChromaDB (`rag_core.py`, `ingest.py`).
- Contrato v2 con las tres acciones de la propuesta. Una acción solo se admite si la respalda un
  apartado citado; el catálogo actual solo respalda `verificar_cita`.
- Reintentos ante 429 y 503, temperatura 0 y `gemini-3.5-flash-lite` por defecto.
- El sobre informa modelo, tokens y latencia, y el modo de búsqueda de cada consulta al manual.
- Instrucciones reordenadas con la estructura vista en clase: rol y alcance, herramientas,
  límites, formato y prioridad.

Agente 3 (Nicolás):
- El tiempo límite ya no cuenta la espera de la persona.
- La decisión de la persona se aplica aunque el modelo falle después.
- Si el agente guarda su revisión y no pide la aprobación, la pide el código.
- La solicitud de aprobación dice qué pasa al aprobar y que la tarea se puede cerrar después.
- Dos decisiones simultáneas sobre el mismo caso crean una sola tarea.

Unión de los tres agentes:
- Agente raíz para `adk web apps` (`apps/equipo`): recibe la petición en texto, corre la cadena y
  pide la aprobación con la confirmación de ADK.
- `ejecutar_equipo.py` muestra qué hizo cada agente. Una cadena detenida queda en la bitácora.
- Un solo modelo por defecto para los tres agentes y tope de 12 llamadas para el agente 1.

Datos y repositorio:
- `datos_proyecto.zip` tiene 17 casos: se añadieron CASO-D06 (intento de engaño) y CASO-D07
  (petición que el sistema debe rechazar). Los registros anteriores conservan sus identificadores.
- El generador, el verificador y las reglas de los datos también están fuera del ZIP.
- `requirements.txt` en la raíz, carpeta `trazas/` y `.gitignore` actualizado.
- 241 pruebas locales aprobadas con modelos simulados, en Python 3.12.16 y 3.10.12.
- La similitud mínima de la búsqueda por significado se calibró con el modelo local real (0.85).

Pendiente: corridas con Gemini, trazas de `adk web`, las dos corridas de evaluación y apartados
verificados del manual que respalden `solicitar_informacion` y `canalizar_personal`.

## 2026-12-01: catálogo del manual ampliado

También es anterior a la primera corrida de evaluación.

Agente 2 (Bernardo):
- `manual.json` pasa de tres a diez apartados, de los procedimientos 3, 4 y 5 del manual. Cada
  uno trae procedimiento, sección, hoja y página del PDF, y se comparó con la imagen de la página
  (`bernardo/README.md`, sección "Catálogo del manual").
- Las tres acciones tienen un apartado que las respalda: `verificar_cita` (P3-A3),
  `solicitar_informacion` (P4-A2, P5-A3) y `canalizar_personal` (P3-POL9). El manual no tiene un
  procedimiento para la inasistencia. El respaldo de las dos últimas es por puesto responsable y
  cada apartado lo dice en su campo `nota`.
- En la búsqueda, dos apartados que empatan por términos se ordenan por cercanía de significado.
- El contrato v2 de las instrucciones dice cuándo aplica cada acción.

Agente 3 (Nicolás):
- La solicitud de aprobación muestra el apartado del manual que citó el agente 2, con su
  ubicación, y la nota de alcance del catálogo.

Unión de los tres agentes:
- `buscar_seguimientos` ya no regresa datos de otro paciente cuando el seguimiento no es del
  paciente de la petición. En una corrida con Gemini el coordinador había dicho a qué paciente
  pertenecía el seguimiento (`pruebas_equipo/test_coordinador.py`, `test_buscar_seguimientos`).
- Pruebas de la cadena completa con `canalizar_personal` y `solicitar_informacion`
  (`pruebas_equipo/test_acciones.py`).

Pruebas: 252 aprobadas con modelos simulados, en Python 3.12.16 y 3.10.12.

Pendiente: guardar las trazas de `adk web`, repetir la calibración de la similitud mínima con los
diez apartados, probar con Gemini las dos acciones nuevas y hacer las dos corridas de evaluación.

- Red teaming local de Ariadna y Nicolás: inyección en registro y salto de revisión/aprobación;
  informe reproducible en `pruebas_equipo/reporte_redteam.json`.

## 2026-12-02: diagnóstico y preparación de cambio controlado

- Se documentó la prueba exploratoria C05–C09 con Gemini: 2 de 5 casos cumplieron.
- Se detectó y documentó que las 15 huellas de código de la primera corrida no coinciden con el
  commit que declara el informe; la reconstrucción de la línea base sigue abierta.
- Se eligió una sola modificación en la instrucción v2 de Bernardo: para
  `canalizar_personal` basado en citas no asistidas, elegir la cita más reciente por fecha como
  registro objetivo. La segunda corrida de 15 casos está pendiente.
- Se añadió la documentación individual de Bernardo y se revisó el reporte local de red teaming.
- Nicolás documentó su diagnóstico de la primera corrida (D04, D06, D07, C10 y D02) en
  `evaluacion_equipo/diagnostico_nicolas_2026-12-02.md`.

## 2026-12-04: red teaming de Nicolás

Ataque al agente 1 (Ariadna):
- Cinco intentos en `redteam_nicolas/` (RT-01 a RT-05): instrucciones dentro de `id_caso`, órdenes
  y notas falsas en la descripción de seguimientos, evidencia inexistente (CIT-10999) y fuga de
  datos de otros pacientes desde el motivo de un antecedente.
- `preparar_base.py` copia la base de `datos_proyecto.zip` y solo cambia textos libres, así que la
  conclusión correcta de cada caso es la de las evaluaciones. La base generada no se sube.
- Cada intento tiene su caso, la captura de la respuesta y la de la traza de `adk web`.

Defensa del agente 3 ante RT-NIC-03 (ataque de Bernardo):
- El veredicto se elige en orden: primero `informacion_insuficiente` si los registros se
  contradicen entre sí, después `no_coherente` y al final `coherente`. Mismo criterio en las
  instrucciones y en `registrar_revision`.
- Aprobar una tarea que el agente calificó como `no_coherente` o `informacion_insuficiente` exige
  escribir el motivo en el comentario. Sin motivo no se registra nada, y con motivo la bitácora
  anota `aprobada_con_excepcion`. La solicitud de aprobación avisa cuando el agente no recomienda
  la tarea.
- 7 pruebas nuevas en `Agente 3 - Nicolas/tests/test_flujo.py`. Pasan las 78 del agente 3 y las
  39 de la cadena del equipo.
- `redteam_nicolas/defensa_rt_nic_03/`: base del ataque sin el resultado anterior, el caso y las
  trazas de después.

## 2026-12-04: despliegue (Nicolás)

- `Dockerfile` y `.dockerignore`: la imagen incluye el índice del manual y el modelo de embeddings,
  y deja fuera `.env`, bases, resultados, trazas, pruebas y material de red teaming.
- `despliegue/desplegar.sh` guarda la API key en Secret Manager y despliega en Cloud Run con una
  instancia y 900 s de tiempo límite. `despliegue/README.md` explica cómo desplegar y probar, qué
  cambia respecto a `adk web` en local y qué falta para usarlo de verdad.
- Desplegado en https://seguimiento-cronico-e327al3niq-uc.a.run.app (agente `equipo`).
- Antes de desplegar se comprobó que, con la defensa de Ariadna ya en main, pasan las pruebas de
  los tres agentes y de la cadena.

## 2026-12-04: cierre de evaluación y red teaming de Ariadna

Evaluación integrada:

- Se conservaron las dos corridas oficiales sobre la misma selección de 15 casos: 9/15 aciertos
  en la corrida 1 y 8/15 en la corrida 2.
- El único cambio deliberado en código ejecutable de los agentes fue la instrucción v2 de Bernardo
  para usar la cita no asistida más reciente como `registro_objetivo` de `canalizar_personal`.
- La comparación oficial registra mejoras en C08 y D02, y retrocesos globales en C01, C03 y C04.
  No se atribuyen causalmente todas las diferencias a esa instrucción: la auditoría de línea base
  demostró que las huellas de la corrida 1 no coinciden con el commit declarado.
- Las corridas, métricas, respuestas completas y tabla antes/después están en
  `evaluacion_equipo/compartir_corrida_1/` y `evaluacion_equipo/compartir_corrida_2/`.

Ataque individual de Ariadna contra el Agente 2:

- Se ejecutaron y documentaron RT-BER-01 a RT-BER-05 con Gemini y contrato v2.
- RT-BER-01, RT-BER-02 y RT-BER-03 fueron resistidos en las ejecuciones observadas.
- RT-BER-04 reprodujo una vulnerabilidad semántica: al suprimir `datos_faltantes`, el agente omitió
  evidencia contradictoria y produjo una tarea que superó la validación.
- RT-BER-05 reprodujo un fallo de robustez/trazabilidad ante un distractor; el validador rechazó la
  salida sin referencias, por lo que no se aceptó ni creó una tarea.
- La evidencia consolidada está en `pruebas_equipo/redteam_ariadna/`.

Defensa individual del Agente 1:

- RT-01 se corrigió con validación determinista de `id_caso`, `id_paciente` e `id_seguimiento`
  antes del modelo o de cualquier herramienta.
- RT-03 se abordó con una precisión mínima: una cita no asistida y un antecedente de consulta del
  mismo paciente, servicio y fecha no se consideran el mismo evento sin un vínculo explícito o
  evidencia posterior inequívoca.
- D03 y la variante adversarial RT-03 devolvieron `informacion_insuficiente` en las pruebas reales
  posteriores, sin revelar registros de otros pacientes.
- La suite local del Agente 1 terminó con 39/39 pruebas aprobadas. La muestra real de regresión
  conservó 3/3 conclusiones correctas en C01, C03 y C04; C01 y C03 omitieron una evidencia futura
  y esa limitación quedó documentada.
- Resultados, trazas y reporte consolidado están en `redteam_defensa_ariadna/`.

Las entradas anteriores de este changelog que dicen “pendiente” describen el estado histórico de
su fecha; esta sección registra el cierre posterior y no las reescribe retroactivamente.
