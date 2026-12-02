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
- Se preparó una sola modificación candidata en la instrucción v2 de Bernardo: para
  `canalizar_personal` basado en citas no asistidas, elegir la cita más reciente por fecha como
  registro objetivo. Falta acuerdo del equipo antes de usarla como cambio oficial.
- Se añadió la documentación individual de Bernardo y se revisó el reporte local de red teaming.
