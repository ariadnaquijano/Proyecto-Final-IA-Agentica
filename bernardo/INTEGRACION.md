# Integración del agente de Bernardo — contrato v1.0

Este módulo recibe un reporte de Ariadna y produce una propuesta para la revisión
de Nicolás. No consulta directamente los expedientes ni registra tareas. La
función pública es `gestion_pendientes.servicio.procesar_reporte`.

## Flujo y responsabilidades

```text
Registros → Ariadna → reporte JSON v1
                          ↓
                procesar_reporte(reporte)
                          ↓
                validación de entrada
                          ↓
             agente ADK ↔ buscar_procedimiento
                          ↓
               validación y trazabilidad
                          ↓
               resultado de integración v1
                          ↓
           Nicolás: revisar, evitar duplicados,
             pedir aprobación y registrar
```

El código de los compañeros todavía debe conectarse a esta frontera. Las pruebas
locales verifican el recorrido del módulo de Bernardo y los formatos de intercambio;
no representan ejecuciones de los agentes de Ariadna o Nicolás.

## Entrada de Ariadna

Usar `contratos/v1/reporte.schema.json` como esquema portable. Los tres identificadores
son textos no vacíos; `evidencia` contiene objetos con `id` único y `detalle`.
`conclusion` describe el hallazgo de Ariadna; no se usa como orden para ejecutar
acciones. `datos_faltantes` siempre es una lista, aunque esté vacía. Los campos
adicionales del reporte se permiten para facilitar futuras ampliaciones.

El reporte es un único objeto JSON, sin texto de presentación ni bloques Markdown.
La función Python también acepta un `dict` serializable. Valida el reporte antes
de llamar al modelo. Las instrucciones incrustadas en los detalles se tratan como
datos no confiables.

Los esquemas JSON validan estructura. La comprobación de IDs de evidencia duplicados,
igualdad de los identificadores entre reporte y propuesta, pertenencia al catálogo y
referencias realmente consultadas corresponde al código Python. JSON Schema no
sustituye esas comprobaciones entre registros.

La entrada de Ariadna sigue exigiendo JSON puro. En la salida del modelo, el control
también puede quitar el envoltorio de un único bloque Markdown `json` (o sin etiqueta)
que contenga exclusivamente la propuesta. Después aplica las mismas comprobaciones
de campos, evidencia y referencias. No extrae JSON de explicaciones ni acepta varios
objetos o bloques. Nicolás recibe siempre un objeto, nunca el bloque Markdown.

La auditoría puede incluir `formato_respuesta`: `json` o `bloque_json` para JSON
interpretado; `vacia`, `texto` o `bloque_markdown` ayudan a diagnosticar una respuesta
que no se pudo interpretar. El formato por sí solo no indica aceptación: también se
debe comprobar `validacion_salida`. No se guarda el texto crudo del modelo en este
diagnóstico. La CLI de evaluación imprime ahora `casos_fallidos` con el error concreto.

## Uso desde Python

Desde la raíz del proyecto y con las dependencias instaladas en `.venv`:

```python
import asyncio
import json
from pathlib import Path
from dotenv import load_dotenv
from gestion_pendientes.servicio import procesar_reporte

load_dotenv(Path(".env"), override=False)
reporte = json.loads(Path("ejemplos/02_ari.json").read_text(encoding="utf-8"))
resultado = asyncio.run(procesar_reporte(reporte))
print(json.dumps(resultado, ensure_ascii=False, indent=2))
```

Dentro de una aplicación que ya tiene un bucle asíncrono, usar directamente
`resultado = await procesar_reporte(reporte)`; no anidar `asyncio.run`.

Opciones de la función:

| Parámetro | Valor predeterminado | Propósito |
|---|---|---|
| `modelo` | `MODELO_GEMINI`, o `gemini-3.5-flash-lite` | Nombre del modelo. También acepta un `BaseLlm` para pruebas. |
| `tiempo_limite` | 60 segundos | Tiempo máximo de ejecución; el cierre de recursos puede añadir hasta cinco segundos. |
| `max_llm_calls` | 6 | Límite de llamadas para evitar ciclos de herramientas indefinidos. |

Cada petición crea una sesión en memoria independiente y cierra su Runner. No
reutiliza el historial de otro paciente ni escribe en la base `.adk` existente.
La función no carga `.env` automáticamente, no modifica credenciales y no reintenta
peticiones completas. Cada llamada al modelo sí se reintenta ante los errores 429 y 503
(4 intentos, espera inicial de 10 s), dentro del tiempo límite. El índice vectorial del manual
se carga antes de empezar a contar ese tiempo. La instancia global `root_agent` sigue disponible para
`adk run gestion_pendientes`.

## Resultado y entrega a Nicolás

`contratos/v1/resultado.schema.json` describe el sobre de respuesta:

| Campo | Contenido |
|---|---|
| `version_contrato` | Siempre `"1.0"`. |
| `id_ejecucion` | UUID de esta ejecución, distinto del identificador del caso. |
| `estado` | `ok`, `revision_tecnica`, `error_entrada` o `error_ejecucion`. |
| `propuesta` | Objeto del contrato original de ocho campos, o `null`. |
| `error` | Código y mensaje de error, o `null`. |
| `auditoria` | Consultas (con el modo de búsqueda), referencias recuperadas y resultado del control de salida. También `modelo`, `llamadas_al_modelo`, `tokens_entrada`, `tokens_salida` (`null` si el modelo no informa uso) y `latencia_ms`. |

Interpretación obligatoria del estado:

- `ok`: hay una propuesta estructuralmente válida y trazable. Puede tener decisión
  `proponer_tarea`, `cerrar_sin_pendiente` o `revision_humana`. No equivale a aprobación
  humana ni certifica que el razonamiento sea correcto.
- `revision_tecnica`: el modelo respondió, pero el formato o fundamento no superó
  los controles. Se entrega una propuesta conservadora de `revision_humana` con
  evidencia y referencias vacías. Debe tratarse como incidencia técnica, no como
  una decisión acertada del modelo.
- `error_entrada`: el reporte fue rechazado antes de consumir el modelo; propuesta `null`.
- `error_ejecucion`: fallo de red/proveedor, límite de llamadas, tiempo agotado o
  imposibilidad de completar/cerrar el procesamiento; propuesta `null`.

Solo cuando `estado == "ok"`, Nicolás puede tomar `resultado["propuesta"]` como
entrada ordinaria de su revisión. La propuesta se ajusta a
`contratos/v1/propuesta.schema.json`. No enviarle el sobre completo a una función que
espere los ocho campos originales. Las incidencias técnicas deben seguir un flujo
explícito de corrección o revisión; no deben convertirse en tareas automáticas.

El agente 3 recibe el sobre completo, sin conversión:
`revision_agent.servicio.revisar_propuesta(resultado)` en `Agente 3 - Nicolas/`. Conviene pasar
el sobre y no solo la propuesta, porque así el agente 3 comprueba `version_contrato == "1.0"` y
`estado == "ok"` antes de usar el modelo. Su `revision/adaptador.py` traduce los nombres
(`cerrar_sin_pendiente`, evidencia como ids, `referencias`). Como el contrato v1 no trae la
acción en una lista cerrada ni el registro sobre el que trata la tarea, el agente 3 registra
`verificar_cita` sobre el seguimiento del caso: es la única tarea que fundamenta el catálogo
actual. Si el catálogo crece y este módulo propone otras acciones, el contrato debe agregar
`accion` y `registro_objetivo`; el agente 3 ya los usa si vienen.

Nicolás conserva la responsabilidad de comprobar correspondencia con registros,
evitar tareas duplicadas y pedir aprobación antes de registrar. `id_ejecucion` es
una traza, no una clave de deduplicación de tareas: los reintentos de un mismo
`id_caso` producirán ejecuciones distintas.

Los mensajes crudos de errores del proveedor no se incluyen en el resultado, para
evitar revelar credenciales. Si están disponibles, el error incluye `http_status`
y un `estado_api` de una lista controlada (por ejemplo `503` y `UNAVAILABLE`). La
CLI de evaluación muestra estos errores además de los conteos, para distinguir
problemas de acceso de incumplimientos de los criterios. La auditoría sí contiene el texto de las consultas al
manual; quien la persista debe tratarla con el mismo cuidado que el reporte.

## Uso desde terminal

La CLI carga el `.env` de esta carpeta respetando las variables ya presentes:

```bash
.venv/bin/python ejecutar_agente.py ejemplos/02_ari.json
.venv/bin/python ejecutar_agente.py ejemplos/02_ari.json --salida propuesta_con_traza.json
```

También admite `-` para leer el JSON desde stdin. La salida predeterminada es el
sobre JSON en stdout. Código de salida `0` para `ok`; `2` para los otros estados o
errores de argumentos/archivos. `--timeout`, `--max-llamadas` y `--modelo` permiten
ajustar la ejecución. Un archivo de salida existente nunca se sobrescribe.

## Comprobación antes de conectar los módulos

```bash
.venv/bin/python -m unittest discover -v
.venv/bin/python evaluar_agente.py --modo contratos
```

Estas instrucciones no llaman a Gemini. El segundo comando ejecuta los 15 casos
con respuestas escritas a mano a través del Runner, la herramienta y los controles.

Para evaluar el modelo real, con conectividad y una cuenta configurada:

```bash
.venv/bin/python evaluar_agente.py --modo real --caso EVAL-001 --salida prueba_gemini.json
.venv/bin/python evaluar_agente.py --modo real --salida evaluacion_gemini.json
```

Los archivos deben ser nuevos. La evaluación se interrumpe si hay un error de
ejecución, para no repetir un bloqueo de red o credenciales en toda la batería.
La descripción de casos y los criterios de revisión están en `evaluacion/README.md`.

## Alcance pendiente de validación externa

La conexión real intentada en esta revisión falló con `ClientConnectorDNSError`.
`evaluacion/resultado_real.json` documenta el intento; no contiene una respuesta de
Gemini ni demuestra la calidad de sus decisiones. La integración con los módulos
de los compañeros también requiere sus implementaciones y una prueba conjunta.
El trabajo de Synthea permanece en pausa y los datos existentes no se modificaron.

## Diagnóstico directo de Gemini

Si la evaluación termina sin propuesta, ejecutar desde una terminal con conectividad:

```bash
.venv/bin/python diagnosticar_gemini.py --salida diagnostico_gemini_01.json
```

El diagnóstico consulta el modelo configurado y luego solicita solamente `OK`, sin
ADK, herramientas ni datos de pacientes. Usa un intento por petición y 30 segundos
por etapa, ajustables con `--timeout`. No modifica `.env`, no muestra claves ni
mensajes crudos del proveedor y no sobrescribe archivos existentes. Imprime el informe
en terminal y opcionalmente lo guarda. Código de salida 0 si ambas etapas terminan
con texto visible; 1 si hay un fallo y 2 para errores de argumentos o archivos.

Si la consulta del modelo falla, el diagnóstico se detiene. Si pasa y falla la
generación, ya se ha separado el acceso al catálogo del servicio de generación. Si
ambas pasan, se debe volver a probar el agente; esta prueba mínima no comprueba el
uso de herramientas ni descarta fallos intermitentes del proveedor.

El segundo intento del usuario (`prueba_gemini_02.json`) registró `ServerError`,
pero el código HTTP no se conservaba entonces y no puede recuperarse de ese archivo.
Las ejecuciones nuevas conservan el código de forma segura.

## Flujo integrado y contrato v2

`procesar_reporte(..., estructurada=True)` pide al modelo acción y objetivo explícitos,
valida la salida con `validar_integrada` y entrega `version_contrato: "2.0"`.
Los esquemas están en `contratos/v2/`. El modo predeterminado conserva v1.
`../ejecutar_equipo.py` conecta los tres agentes sobre la misma base de trabajo,
con aprobación humana de Nicolás. Ver el README raíz para ejecución y límites de la verificación local.

En v2, `accion` es `verificar_cita`, `solicitar_informacion` o `canalizar_personal`, y
`area_destino` es texto solo con `canalizar_personal`. El validador exige que un apartado citado
respalde la acción (campo `acciones` de `manual.json`). Desde el 1 de diciembre de 2026 el
catálogo respalda las tres: `verificar_cita` con P3-A3, `solicitar_informacion` con P4-A2 o P5-A3
y `canalizar_personal` con P3-POL9. Una propuesta que no cita el apartado que respalda su acción
se rechaza; si ningún apartado recuperado la respalda, el agente debe escalar con
`revision_humana` (README, sección "Acciones que puede proponer").
