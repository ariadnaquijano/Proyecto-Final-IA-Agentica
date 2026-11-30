# Proyecto-Final-IA-Agentica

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

## Ejecutar el equipo completo

El flujo secuencial de `flujo_equipo.procesar_caso` ejecuta tres agentes ADK:
Ariadna investiga → Bernardo propone → Nicolás revisa → una persona decide.
Este orden permite una revisión independiente antes de registrar tareas.

Desde la raíz, usando el entorno existente:

```bash
bernardo/.venv/bin/python ejecutar_equipo.py agente_seguimiento/ejemplos/caso_c05.json --modelo gemini-3.5-flash-lite --salida resultados_equipo/caso_c05_01.json
```

Configura tu clave local en `.env` o en el `.env` de uno de los agentes. La CLI carga
primero el archivo raíz, luego Bernardo, Ariadna y Nicolás; respeta variables ya definidas.
No compartas esos archivos. El modelo de `--modelo` se aplica a los tres roles.
Para preparar una copia nueva en macOS/Linux (Python 3.11 o posterior):

```bash
git pull --ff-only
python3 -m venv .venv
.venv/bin/python -m pip install -r agente_seguimiento/requirements.txt -r bernardo/requirements-test.txt
```

Crea un `.env` local en la raíz con `GOOGLE_API_KEY=tu_clave` y
`GOOGLE_GENAI_USE_VERTEXAI=FALSE`, sin sobrescribir una configuración existente.
En esta instalación nueva, sustituye `bernardo/.venv/bin/python` por `.venv/bin/python`
en los comandos de este README. En Windows utiliza `.venv\Scripts\python.exe`.
Los tres agentes usan Google ADK 1.39.1; el entorno local comprobado usa Python 3.14.2.

La consola muestra la propuesta, evidencia y recomendación de Nicolás antes de preguntar
`s/n`, nombre y comentario. Un rechazo requiere comentario. `--sin-decidir` permite
investigar y revisar dejando la tarea en `pendiente_aprobacion`; nunca aprueba automáticamente.
El JSON de salida conserva los resultados y auditorías de las tres etapas. Elige un nombre
nuevo para cada informe. `--timeout` es por agente; la entrada interactiva de terminal es
bloqueante y requiere que la persona conteste para continuar.

Los tres agentes usan `resultados_equipo/base_trabajo.db`, una copia persistente de la base
del ZIP. `--db ruta.db` selecciona otra base de trabajo. Si existe, se reutiliza; debe contener
las tablas del dataset del equipo. No apuntes esta opción al archivo fuente original.
Ariadna solo lee; Nicolás guarda revisión, aprobación y tareas en la copia. Reutilizar la copia
permite detectar tareas duplicadas. La base y los informes quedan excluidos de Git.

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
El catálogo actual permite `verificar_cita` respaldada por P3-A3; otras acciones se escalan
como `revision_humana` hasta ampliar el corpus verificado. El objetivo debe ser el seguimiento
investigado o una cita/solicitud incluida en la evidencia. Nicolás vuelve a comprobar su
existencia y pertenencia. Los esquemas están en `bernardo/contratos/v2/`.
El modo individual v1 y sus ejemplos siguen disponibles. El adaptador no deduce acciones.

Si Ariadna o Bernardo devuelve un error o `revision_tecnica`, el flujo se detiene antes del
siguiente agente. Una propuesta válida de `revision_humana` sí llega a Nicolás sin registrar
tareas. Los cierres se revisan con sus reglas de cierre; las observaciones quedan en el informe.

### Verificación local

Última validación: **184 pruebas aprobadas**, con modelos simulados y sin llamadas a Gemini:
102 de Bernardo, 22 de Ariadna, 56 de Nicolás y 4 del flujo integrado.
Estas últimas cubren aprobación, rechazo, espera, reintentos, revisión humana y errores.


```bash
bernardo/.venv/bin/python -m unittest discover -s pruebas_equipo -v
```

Estas pruebas recorren los tres Runners, herramientas, SQLite y confirmación ADK con modelos
simulados: no miden el razonamiento de Gemini. La corrida real integrada y sus trazas de
aprobación/rechazo siguen pendientes. No presentar los 15 casos antiguos de Bernardo como una
evaluación de los tres agentes ni del nuevo contrato v2.
