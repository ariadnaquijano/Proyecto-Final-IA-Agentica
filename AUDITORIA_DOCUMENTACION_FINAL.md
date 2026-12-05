# Auditoría final de documentación y evidencias

Fecha: 4 de diciembre de 2026. Alcance: archivos versionados del repositorio. No se ejecutaron
Gemini, evaluaciones oficiales ni ataques nuevos durante esta auditoría.

## Resultado ejecutivo

El repositorio contiene la implementación y evidencia necesaria para demostrar tres agentes ADK,
herramientas de función, RAG, aprobación humana, generación de datos sintéticos, dos corridas de 15
casos, red teaming de ataque y defensa, trazas y despliegue en Cloud Run. Las evidencias principales
están versionadas y los enlaces Markdown revisados existen.

La limitación más importante es la procedencia de la corrida 1: las huellas registradas no coinciden
con el commit declarado. Esta discrepancia está documentada y obliga a tratar la comparación 9/15 →
8/15 como una comparación de resultados observados, no como prueba causal pura del cambio
controlado.

## Matriz de cumplimiento verificable

| Requisito de la rúbrica | Estado en el repositorio | Evidencia principal | Observación |
|---|---|---|---|
| Google ADK con versión fija | Completo | `requirements.txt`; requisitos de los tres agentes | `google-adk==1.39.1`. |
| Tres agentes distintos y orquestación | Completo | `agente_seguimiento/`; `bernardo/gestion_pendientes/`; `Agente 3 - Nicolas/revision_agent/`; `flujo_equipo.py`; `apps/equipo/agent.py` | Investigación → propuesta → revisión/aprobación. |
| Dos tipos de herramientas | Completo | Funciones de los tres agentes; `bernardo/gestion_pendientes/rag_core.py` y `manual.json` | Herramientas Python/SQLite y RAG local/híbrido. No se usa MCP. |
| Herramientas con permisos acotados | Completo | `agente_seguimiento/herramientas.py`; `datos.py`; validadores de Bernardo y Nicolás | Agente 1 solo lectura; escritura reservada a la etapa aprobada. |
| Aprobación humana antes de escribir | Completo | `apps/equipo/agent.py`; servicio/herramientas del Agente 3; `trazas/01_*` y `trazas/02_*` | Hay evidencia visual de aprobación y rechazo; las evaluaciones usan `decidir=None`. |
| Contratos e integración | Completo | `bernardo/contratos/v1/`, `v2/`; `flujo_equipo.py`; pruebas de integración | Las fronteras validan identificadores, evidencia, propuesta y revisión. |
| Datos sintéticos y generadores | Completo | `datos_proyecto.zip`; `datos_proyecto/REGLAS.md`; `datos_proyecto/generar_datos.py`; `datos_synthea/` | Semilla y reglas documentadas; 17 casos, 15 seleccionados. |
| 15 casos y al menos cinco difíciles | Completo | `evaluacion_equipo/seleccion_15.json`; `datos_proyecto/REGLAS.md` | La selección es inmutable y no contiene respuestas esperadas. |
| Dos corridas sobre los mismos casos | Completo con limitación | `compartir_corrida_1/`; `compartir_corrida_2/`; `comparacion_oficial.md` | 9/15 y 8/15; procedencia de corrida 1 no reconstruible exactamente. |
| Un solo cambio controlado | Completo como intervención declarada | `evaluacion_equipo/CAMBIO_CONTROLADO_OBJETIVO.md`; hashes de las corridas | Solo cambió la instrucción v2 de Bernardo; no atribuir causalidad total por la limitación anterior. |
| Métricas, herramientas, evidencias y errores por caso | Completo | JSON completos de ambas corridas | Conservan respuestas, auditorías, tokens y latencias disponibles; valores ausentes no se inventan. |
| Continuidad ante errores y bases aisladas | Completo | `evaluar_equipo.py`; directorios de bases y JSON oficiales | Corrida 1 registró 2 errores técnicos y corrida 2, 5, sin perder los demás casos. |
| Red teaming individual de Ariadna: ataque | Completo | `pruebas_equipo/redteam_ariadna/REPORTE_REDTEAM_ARIADNA_ATAQUE.md` y archivos RT-BER-01 a 05 | Cinco ataques con criterios, resultados y trazas; se documentan límites de repetición. |
| Red teaming individual de Ariadna: defensa | Completo con limitación | `redteam_nicolas/`; `redteam_defensa_ariadna/REPORTE_REDTEAM_ARIADNA_DEFENSA.md` | Cinco ataques analizados; RT-01 y RT-03 corregidos; muestra de regresión 3/3 con omisiones de evidencia en C01/C03. |
| Pruebas locales del Agente 1 | Completo | `agente_seguimiento/tests/`; informe de defensa | 39/39 posteriores a las defensas. |
| Trazas de `adk web` | Completo en cobertura mínima; ampliable | `trazas/01_aprobada_SEG-0004.png`; `trazas/02_rechazada_intento_de_engano_SEG-0081.png` | Dos recorridos reales con decisión humana; faltan capturas visuales de otros desenlaces. |
| README y CHANGELOG | Completo | `README.md`; `CHANGELOG.md` | Actualizados al cierre y conservan historia previa. |
| Ausencia de credenciales versionadas | Completo en revisión estática | `.gitignore`; archivos `.env.example`; búsqueda sobre archivos rastreados | No se encontró `.env` real ni patrón de API key rastreado. |
| Commits de los tres integrantes | Completo | historial Git (`git shortlog --all`) | Hay commits atribuibles a Ariadna, Bernardo y Nicolás. |
| Despliegue Cloud Run | Documentado; servicio vivo no verificado en esta auditoría | `Dockerfile`; `despliegue/README.md`; URL en `README.md` | No se hizo una llamada externa. |
| Estimación monetaria y proyección a seis meses | No verificable en los archivos auditados | Tokens y latencias sí están en las corridas | Debe comprobarse en el reporte final; no hay tarifa/versionado de cálculo en estos documentos. |
| Evidencia bibliográfica del problema y mitigación de riesgos | No verificable por completo en este alcance | Propuesta y reporte final externos al repositorio auditado | Confirmar que el reporte final cite fuentes y cubra riesgos, factibilidad y mitigaciones. |

## Mapa de evidencia

- Evaluación: `evaluacion_equipo/seleccion_15.json`, carpetas `compartir_corrida_1/` y
  `compartir_corrida_2/`, diagnósticos individuales, `AUDITORIA_LINEA_BASE.md` y
  `CAMBIO_CONTROLADO_OBJETIVO.md`.
- Ataque de Ariadna: `pruebas_equipo/redteam_ariadna/`, con entradas, arneses, resultados, trazas e
  informe consolidado RT-BER-01 a RT-BER-05.
- Defensa de Ariadna: ataques originales en `redteam_nicolas/` y resultados posteriores en
  `redteam_defensa_ariadna/`, incluido el informe consolidado y la muestra C01/C03/C04.
- Aprobación humana: dos capturas de `adk web` en `trazas/` y pruebas del coordinador/Agente 3.
- Despliegue: `Dockerfile`, `.dockerignore`, `despliegue/desplegar.sh` y `despliegue/README.md`.

## Integridad comprobada

1. Los archivos compartibles de ambas corridas, sus comparaciones, los dos informes consolidados de
   Ariadna y las dos capturas de aprobación/rechazo existen y están rastreados por Git.
2. Los enlaces Markdown locales de los documentos auditados resolvieron a archivos existentes.
3. No se encontró un `.env` real rastreado; solo hay archivos `.env.example`.
4. No se encontró un patrón de clave de Google en los archivos rastreados revisados.
5. Las dos capturas de `adk web` se inspeccionaron visualmente y no muestran claves ni credenciales;
   sí muestran identificadores sintéticos e identificadores técnicos de invocación.
6. Las respuestas esperadas permanecen en el evaluador/dataset y no forman parte de la selección
   entregada a los agentes.

## Pendientes obligatorios antes de entregar

1. Confirmar en el reporte final —que no forma parte de esta auditoría del repositorio— la
   estimación de costo y proyección a seis meses exigida por la rúbrica.
2. Mantener visible la discrepancia de procedencia de la corrida 1 y evitar cualquier afirmación de
   que el cambio controlado causó por sí solo todas las diferencias de la corrida 2.
3. Verificar que el reporte final conserve la limitación de completitud de evidencia observada en
   C01 y C03 después de las defensas, sin presentarla como una regresión causal demostrada.

## Pendientes opcionales

- Añadir capturas de `adk web` de cierre sin tarea, rechazo de entrada y las otras acciones para
  ampliar cobertura visual.
- Repetir RT-BER-05 o las pruebas con omisión de evidencia si se desea evidencia estadística; no es
  necesario para conservar los cinco intentos ya documentados.
- Añadir un cálculo monetario versionado si el equipo quiere que el repositorio, además del reporte,
  reproduzca la proyección de costo.

No se recomienda volver a ejecutar o alterar las corridas oficiales para resolver estos pendientes.

No se identificó un archivo indispensable faltante para demostrar el trabajo individual de Ariadna
o la ejecución técnica del equipo. Los dos puntos no verificables —costo a seis meses y sustento
bibliográfico/riesgos— pertenecen al reporte final; deben confirmarse allí antes de entregar.
