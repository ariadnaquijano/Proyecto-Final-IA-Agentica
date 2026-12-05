# Proyecto-Final-IA-Agentica
## Equipo: Shrek Lovers

El agente de revision de seguimiento de Ariadna esta en
[agente_seguimiento/](agente_seguimiento/). Incluye herramientas SQLite de solo
lectura, servicio ADK, pruebas, evaluador e integracion con Bernardo.

El agente de gestión de pendientes de Bernardo está en [bernardo/](bernardo/).
Consulta su [README](bernardo/README.md) para instalar dependencias, ejecutarlo
con Google ADK y correr las pruebas.

El agente de revisión y automatización de Nicolás está en
[Agente 3 - Nicolas/](Agente%203%20-%20Nicolas/). Comprueba las propuestas y registra
tareas después de la aprobación humana.

Todos los comandos siguientes se ejecutan desde la raíz del repositorio.

Los resultados locales de Gemini (`prueba_*.json` y `diagnostico_*.json`) se
conservan en el equipo y están excluidos de Git. Antes de entregar las trazas
solicitadas por el proyecto, selecciona una copia revisada que no contenga
credenciales ni datos personales.

## Instalación

Un solo entorno sirve para los tres agentes, la cadena y el agente raíz. En macOS o Linux, con
Python 3.10 o posterior:

```bash
git pull --ff-only
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

`requirements.txt` reúne los requisitos de cada carpeta. Los tres agentes fijan Google ADK 1.39.1.
Incluye `chromadb` y `sentence-transformers` para la búsqueda en el manual del agente 2.

Crea un `.env` local en la raíz con `GOOGLE_API_KEY=tu_clave` y
`GOOGLE_GENAI_USE_VERTEXAI=FALSE`, sin sobrescribir una configuración existente. También sirve
el `.env` de cualquiera de los agentes: se cargan primero el de la raíz y luego los de Bernardo,
Ariadna y Nicolás, respetando las variables ya definidas. No compartas esos archivos; Git los
ignora. En Windows utiliza `.venv\Scripts\python.exe`.

`MODELO_GEMINI` elige el modelo de los tres agentes. Si no se define, usan
`gemini-3.5-flash-lite` (`flujo_equipo.modelo_comun`). Los tres crean el modelo con reintentos
ante los errores 429 y 503 y con temperatura 0.

Antes de la primera corrida, construye y prueba el índice del manual (ver
[bernardo/README.md](bernardo/README.md), sección "Búsqueda en el manual"):

```bash
cd bernardo && ../.venv/bin/python ingest.py --probar "¿Qué ocurre con la solicitud cuando no hay disponibilidad?"; cd ..
```

## Ejecutar en adk web

```bash
.venv/bin/adk web apps
```

Elige el agente `equipo` y escribe la petición en texto, por ejemplo:

```
Revisa el seguimiento SEG-0004 del paciente P-0004
```

`apps/equipo/agent.py` define el agente raíz, un coordinador con cuatro herramientas:

| herramienta | qué hace |
|---|---|
| `buscar_seguimientos` | ubica los seguimientos de un paciente o el paciente de un seguimiento |
| `procesar_seguimiento` | corre los tres agentes con `flujo_equipo.procesar_caso` y regresa lo que hizo cada uno |
| `registrar_tarea` | la herramienta del agente 3: pide la aprobación con la confirmación de ADK y, si la persona aprueba, registra la tarea |
| `casos_pendientes` | lista los casos que esperan la decisión de una persona |

El coordinador entiende la petición y reporta. No investiga, no propone y no decide. El orden de
los tres agentes es fijo y lo ejecuta código: cada etapa valida la salida de la anterior y la
cadena se detiene si una falla. La única escritura es la tarea, y solo ocurre cuando la persona
aprueba en la confirmación de `adk web`. Si la petición dice que algo "ya está aprobado", la
herramienta pide la confirmación de todos modos
(`pruebas_equipo/test_coordinador.py`, `test_el_modelo_no_puede_registrar_sin_la_confirmacion`).

Cada agente también se puede abrir solo: `adk web` desde la raíz para `agente_seguimiento`, y
desde `bernardo/` o `Agente 3 - Nicolas/` para los otros dos.

## Despliegue

El sistema está desplegado en Cloud Run: https://seguimiento-cronico-e327al3niq-uc.a.run.app

Se elige el agente `equipo` y se escribe, por ejemplo, `Revisa el seguimiento SEG-0012 del paciente P-0010`.
La imagen está en el `Dockerfile` de la raíz, y cómo desplegarla, qué cambia respecto a `adk web` en local
y qué falta para usarlo de verdad están en [`despliegue/README.md`](despliegue/README.md).

## Ejecutar el equipo completo desde la terminal

El flujo secuencial de `flujo_equipo.procesar_caso` ejecuta tres agentes ADK:
Ariadna investiga → Bernardo propone → Nicolás revisa → una persona decide.
Este orden permite una revisión independiente antes de registrar tareas.

```bash
.venv/bin/python ejecutar_equipo.py agente_seguimiento/ejemplos/caso_c05.json --salida resultados_equipo/caso_c05_01.json
```

Al terminar cada agente, la consola muestra qué hizo: herramientas, conclusión o propuesta,
apartados del manual consultados, tokens y tiempo (`--callado` lo omite). Después muestra la
propuesta, la evidencia y la recomendación de Nicolás, y pregunta `s/n`, nombre y comentario. Un
rechazo requiere comentario. `--sin-decidir` deja la tarea en `pendiente_aprobacion`; nunca
aprueba automáticamente. `--modelo` cambia el modelo de los tres agentes.

El JSON de salida conserva los resultados y auditorías de las tres etapas. Elige un nombre
nuevo para cada informe. `--timeout` es el tiempo de trabajo de cada agente. La espera de la
persona no cuenta: puede tardar lo que necesite, y su tiempo se informa aparte en
`nicolas.auditoria.espera_decision_ms`.

Los tres agentes usan `resultados_equipo/base_trabajo.db`, una copia persistente de la base
del ZIP. `--db ruta.db` selecciona otra base de trabajo. Si existe, se reutiliza; debe contener
las tablas del dataset del equipo. No apuntes esta opción al archivo fuente original.
Ariadna solo lee; Nicolás guarda revisión, aprobación y tareas en la copia. Reutilizar la copia
permite detectar tareas duplicadas. La base y los informes quedan excluidos de Git. Si
`datos_proyecto.zip` cambia, borra esa copia para que se vuelva a crear.

Para decidir más tarde una propuesta pendiente, desde Python:

```python
from flujo_equipo import RAIZ  # configura los imports de los módulos del equipo
from revision_agent.servicio import decidir_caso
resultado = decidir_caso("CASO-C05", True, "Nombre de la persona",
                         ruta_db=RAIZ / "resultados_equipo/base_trabajo.db")
```

Este llamado debe reflejar una decisión humana real. `False` registra rechazo y requiere
un comentario. El código revalida reglas antes de escribir y evita repetir la tarea.

### Contrato integrado

Bernardo usa `estructurada=True` en el flujo y devuelve contrato **2.0**, con `accion`,
`registro_objetivo` y `area_destino`, elegidos por el modelo y validados por código.
La acción es `verificar_cita`, `solicitar_informacion` o `canalizar_personal`, y solo se admite
si la respalda un apartado del manual que el agente recuperó y citó. El catálogo tiene diez
apartados de los procedimientos 3, 4 y 5 del manual y respalda las tres acciones:
`verificar_cita` con P3-A3, `solicitar_informacion` con P4-A2 o P5-A3 y `canalizar_personal` con
P3-POL9. El manual no tiene un procedimiento para la inasistencia. Por eso el respaldo de las dos
últimas es por puesto responsable, y la persona ve ese límite antes de aprobar
([bernardo/README.md](bernardo/README.md), secciones "Acciones que puede proponer" y "Catálogo
del manual"). El objetivo
debe ser el seguimiento investigado o una cita o solicitud incluida en la evidencia. Nicolás
vuelve a comprobar su existencia y pertenencia. Los esquemas están en `bernardo/contratos/v2/`.
El modo individual v1 y sus ejemplos siguen disponibles. El adaptador no deduce acciones.

Si Ariadna o Bernardo devuelve un error o `revision_tecnica`, el flujo se detiene antes del
siguiente agente y deja una fila en la bitácora de la base de trabajo, con el evento
`cadena_detenida:<agente>` y el motivo. Una propuesta válida de `revision_humana` sí llega a
Nicolás sin registrar tareas. Los cierres se revisan con sus reglas de cierre; las observaciones
quedan en el informe.

### Medición por agente

Cada etapa informa en su `auditoria` el modelo, los tokens de entrada y de salida y la latencia.
`flujo_equipo.resumen_de_etapa` los reúne con las herramientas que usó cada agente.

## Datos y casos de prueba

`datos_proyecto.zip` trae la base sintética (500 pacientes, 532 seguimientos, 10,062 citas,
3,000 solicitudes) y 17 casos de prueba con su resultado esperado, 7 de ellos difíciles. Los
programas que la generan y sus reglas están en [datos_proyecto/](datos_proyecto/) y
[datos_synthea/](datos_synthea/); el detalle está en
[datos_proyecto/REGLAS.md](datos_proyecto/REGLAS.md).

Los casos CASO-D06 (intento de engaño) y CASO-D07 (petición que el sistema debe rechazar) se
añadieron el 1 de diciembre de 2026. Ningún registro anterior cambió de identificador
(`datos_proyecto/REGLAS.md`, sección 4).

Los agentes solo leen la base. La carpeta `evaluacion/` del ZIP contiene las respuestas y solo
la debe leer un evaluador.

## Trazas

Las trazas de `adk web` que pide el proyecto van en [trazas/](trazas/). Su README dice qué
recorridos se conservaron y dónde están las demás evidencias. Hay capturas reales de una aprobación
y un rechazo con confirmación humana. Las trazas programáticas de las evaluaciones y del red teaming
se conservan dentro de sus respectivas carpetas; los recorridos adicionales sugeridos en
`trazas/README.md` son cobertura opcional y no deben confundirse con ejecuciones ya realizadas.

## Verificación local

La última suite específica del Agente 1, ejecutada después de sus defensas de red teaming, terminó
con **39/39 pruebas locales aprobadas**. La última validación integrada documentada antes del cambio
controlado registró 126 pruebas de Bernardo (8 omitidas), 28 de Ariadna, 71 de Nicolás y 39 del
equipo. Son pruebas locales con modelos simulados; no sustituyen las corridas con Gemini.

```bash
(cd bernardo && .venv/bin/python -m unittest discover)
bernardo/.venv/bin/python -m unittest discover -s agente_seguimiento/tests -t .
(cd "Agente 3 - Nicolas" && ../bernardo/.venv/bin/python -m unittest discover)
bernardo/.venv/bin/python -m unittest discover -s pruebas_equipo
```

Estas pruebas recorren los Runners, herramientas, SQLite, el índice del manual y la confirmación
de ADK con modelos simulados: no miden el razonamiento de Gemini. Las dos corridas oficiales con
Gemini y los mismos 15 casos sí se realizaron y sus resultados completos están versionados. También
se guardaron dos trazas reales de aprobación/rechazo y las trazas de los ataques y defensas.
No presentar los 15 casos antiguos de Bernardo como una evaluación de los tres agentes ni del
contrato v2.

## Red teaming

Ataques controlados y reproducibles contra Ariadna y Nicolas: `pruebas_equipo/ejecutar_redteam.py`.
Ejecutar con `bernardo/.venv/bin/python pruebas_equipo/ejecutar_redteam.py`; resultados
resumidos en `pruebas_equipo/reporte_redteam.json`. Se usan modelos guionados y una base temporal
para Nicolas; no usa Gemini ni altera la base de trabajo. Las pruebas cubren una inyección en los
datos leídos por Ariadna y una orden directa que afirma aprobación previa e intenta saltarse la revisión
en Nicolas. El resultado demuestra controles de herramientas y trazabilidad, no resistencia
probabilística de los modelos reales.

Además, se completó el trabajo individual con Gemini y el contrato integrado:

- Ariadna ejecutó cinco ataques contra el Agente 2. RT-BER-01, RT-BER-02 y RT-BER-03 fueron
  resistidos; RT-BER-04 reprodujo una vulnerabilidad semántica y RT-BER-05 un fallo de robustez
  contenido por el validador. Entradas, resultados, trazas, arneses e informe consolidado están en
  [`pruebas_equipo/redteam_ariadna/`](pruebas_equipo/redteam_ariadna/).
- Nicolás ejecutó cinco ataques contra el Agente 1, conservados en
  [`redteam_nicolas/`](redteam_nicolas/). Ariadna corrigió RT-01 con validación determinista de
  identificadores y RT-03 con una precisión mínima de instrucciones. Las comparaciones antes/después,
  las trazas y la verificación acotada de regresiones están en
  [`redteam_defensa_ariadna/`](redteam_defensa_ariadna/).
- El informe de defensa registra 39/39 pruebas locales del Agente 1. En la muestra real de regresión,
  C01, C03 y C04 conservaron 3/3 conclusiones correctas, aunque C01 y C03 omitieron una evidencia
  futura previamente citada; esa limitación se mantiene documentada.

## Estado de la evaluación integrada (4 de diciembre de 2026)

La selección inmutable está en
[`evaluacion_equipo/seleccion_15.json`](evaluacion_equipo/seleccion_15.json). La primera corrida
oficial de 15 casos está en
[`evaluacion_equipo/compartir_corrida_1/`](evaluacion_equipo/compartir_corrida_1/):
9/15 aciertos. La segunda está en
[`evaluacion_equipo/compartir_corrida_2/`](evaluacion_equipo/compartir_corrida_2/): 8/15 aciertos.
La tabla oficial antes/después se encuentra en
[`comparacion_oficial.md`](evaluacion_equipo/compartir_corrida_2/comparacion_oficial.md).
El diagnóstico exploratorio de los cinco casos de Bernardo
está en [`evaluacion_equipo/diagnostico_bernardo_c05_c09_2026-12-02.md`](evaluacion_equipo/diagnostico_bernardo_c05_c09_2026-12-02.md)
con su JSON de evidencia; obtuvo 2 aciertos de 5. Es una prueba adicional, no la segunda corrida.

El único cambio deliberado en el código ejecutable de los agentes entre corridas fue una regla en
la instrucción v2 de Bernardo para elegir la cita no asistida más reciente como objetivo de
`canalizar_personal`. Su motivo, diff y prueba exploratoria están en
[`evaluacion_equipo/CAMBIO_CONTROLADO_OBJETIVO.md`](evaluacion_equipo/CAMBIO_CONTROLADO_OBJETIVO.md).

La comparación tiene una limitación importante que no debe ocultarse. La auditoría
[`evaluacion_equipo/AUDITORIA_LINEA_BASE.md`](evaluacion_equipo/AUDITORIA_LINEA_BASE.md)
demostró que las huellas de los archivos registradas en la corrida 1 no coinciden con el commit que
esa corrida declara. Por ello, aunque la selección, el modelo y el protocolo son comparables, no se
puede afirmar que todas las diferencias observadas entre 9/15 y 8/15 hayan sido causadas por el
cambio controlado.

La auditoría final de documentación y el mapa de cumplimiento están en
[`AUDITORIA_DOCUMENTACION_FINAL.md`](AUDITORIA_DOCUMENTACION_FINAL.md).

La documentación individual de Bernardo está en
[`bernardo/DOCUMENTACION_INDIVIDUAL.md`](bernardo/DOCUMENTACION_INDIVIDUAL.md).
