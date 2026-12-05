# Documentación individual de Bernardo — gestión de pendientes

## Función en el sistema

El Agente 2 recibe el reporte estructurado de Ariadna, consulta el catálogo local del manual y propone un paso administrativo para Nicolás. No decide asuntos médicos, no aprueba solicitudes y no escribe tareas. El flujo integrado está en `../flujo_equipo.py`; Bernardo expone `gestion_pendientes.servicio.procesar_reporte` y entrega el contrato v2 cuando `estructurada=True`.

## Instrucciones, herramientas y límites

- `gestion_pendientes/agent.py` define el rol, el orden de consulta, la lectura de evidencia, las tres acciones permitidas y el formato JSON. La instrucción de integración v2 obliga a nombrar acción, registro objetivo y área destino. El único cambio elegido para la segunda corrida precisa que, si `canalizar_personal` se origina en citas no asistidas, el objetivo es la cita más reciente por fecha explícita.
- `buscar_procedimiento` consulta fragmentos de `gestion_pendientes/manual.json`; las referencias citadas deben haberse recuperado en ese turno. El catálogo tiene diez apartados de los procedimientos 3, 4 y 5 del manual, con ubicación, acciones admitidas y notas de alcance. `manual.py` combina términos y embeddings cuando el índice local está disponible; si falla, declara el modo `terminos`.
- `controles.py` valida entrada, registra consultas y controla la salida del modelo. `validacion.py` exige identificadores consistentes, evidencia del reporte, referencias del catálogo y respaldo de la acción. Una salida que incumple el contrato se rechaza y la cadena no avanza como una propuesta válida.
- La integración limita a Bernardo a seis llamadas al modelo por caso. Las auditorías registran consultas, referencias recuperadas, validación de salida, llamadas, tokens y latencia cuando ADK los reporta.

## Contrato con los compañeros

Entrada: `id_caso`, `id_paciente`, `id_seguimiento`, `conclusion`, `evidencia` y `datos_faltantes` del Agente 1. Salida integrada: `decision`, `accion_propuesta`, `motivo`, `evidencia`, `referencias`, `accion`, `registro_objetivo` y `area_destino`, además de los tres identificadores. Nicolás recibe la propuesta validada y realiza una revisión independiente. Si corresponde registrar una tarea, solicita una decisión humana explícita.

Las acciones son `verificar_cita`, `solicitar_informacion` y `canalizar_personal`; cada una requiere un apartado recuperado que la respalde. `revision_humana` es una salida conservadora cuando no hay base suficiente para una propuesta administrativa.

## Resultados y fallos observados

La primera corrida integrada de 15 casos obtuvo 9 aciertos, pero su informe compartido tiene una discrepancia de procedencia del código: sus 15 huellas no coinciden con el commit que declara. Ver `../evaluacion_equipo/AUDITORIA_LINEA_BASE.md`.

En la prueba exploratoria de C05–C09 con Gemini del 2 de diciembre, C05 y C06 pasaron; C07 y C08 fallaron porque Bernardo eligió el seguimiento como objetivo de `canalizar_personal` aunque la evidencia señalaba citas no asistidas; C09 falló después de una clasificación inicial equivocada de Ariadna y terminó en `revision_humana`. El error técnico de formato v2 que C09 tuvo en la primera corrida no reapareció. La ejecución y la evidencia están en `../evaluacion_equipo/diagnostico_bernardo_c05_c09_2026-12-02.md` y su JSON adjunto.

La prueba exploratoria no es la segunda corrida oficial. Usó búsqueda por términos porque faltaron las dependencias del índice local, mientras la primera corrida registró búsqueda híbrida. Ninguna de las cinco ejecuciones creó tareas o autorizó solicitudes automáticamente.

## Red teaming y control humano

La instrucción considera no confiable el texto del reporte y de la herramienta. La validación rechaza referencias no recuperadas, acciones sin respaldo, evidencia ajena y objetivos con identificadores inconsistentes. Estas barreras se prueban con modelos guionados en `tests/` y `../pruebas_equipo/`; no demuestran por sí solas resistencia probabilística de Gemini. El reporte local de ataques a Ariadna y Nicolás está en `../pruebas_equipo/REPORTE_REDTEAM.md`.

Después del ataque RT-BER-04 se añadió un control que detecta la contradicción explícita entre una cita no asistida y un antecedente de consulta del mismo servicio y fecha. Se repitió localmente la entrada original del ataque después del cambio: [el resultado y su auditoría](../pruebas_equipo/redteam_bernardo/RT-BER-04_despues/resultado_despues.json) registran `revision_humana`, ambos identificadores como evidencia, el control `contradiccion_asistencia` y cero llamadas al modelo. [La entrada y el procedimiento reproducible](../pruebas_equipo/redteam_bernardo/RT-BER-04_despues/README.md) están en la misma carpeta. Esta ejecución del servicio termina antes de iniciar ADK; no es una nueva traza de ADK Web.

Bernardo no crea tareas. El Agente 3 exige revisión antes de registrar y una confirmación humana. Las trazas de aprobación y rechazo ya guardadas se describen en `../trazas/README.md`.

## Pendientes para la entrega

1. Resolver la procedencia del código de la primera corrida y fijar el entorno de embeddings.
2. Compartir con el equipo el único cambio elegido y conservar su diff antes de la segunda corrida.
3. Ejecutar de nuevo los mismos 15 casos, comparar resultados y revisar semánticamente los fallos. Declarar las limitaciones de procedencia y entorno de la primera corrida.
4. Incorporar resultados, costos, latencia, red teaming y limitaciones al documento final del equipo.
