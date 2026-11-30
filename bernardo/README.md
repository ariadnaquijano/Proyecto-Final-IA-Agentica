# Agente de gestión de pendientes · Bernardo

## Estructura y alcance

Esta carpeta implementa el agente de Bernardo. Recibe un reporte JSON de Ariadna,
consulta un catálogo local y devuelve una propuesta para Nicolás. Los agentes de
Ariadna y Nicolás, la orquestación entre los tres y el registro de tareas no están
incluidos; los archivos de `ejemplos/` representan sus contratos de intercambio.

- `gestion_pendientes/agent.py`: agente de Google ADK y sus instrucciones.
- `gestion_pendientes/manual.py` y `manual.json`: búsqueda por palabras y catálogo de tres actividades.
- `gestion_pendientes/validacion.py`: validación compartida del reporte y la propuesta, sin dependencias externas.
- `gestion_pendientes/controles.py`: callbacks de ADK para validar la entrada, registrar las referencias consultadas y comprobar la respuesta final.
- `gestion_pendientes/servicio.py`: función pública asíncrona, sesiones aisladas, límites de ejecución y resultado con auditoría.
- `contratos/v1/`: esquemas JSON de reporte, propuesta y resultado de integración.
- `evaluacion/`: 15 casos de aceptación, cinco difíciles, con criterios y resultados de prueba.
- `probar.py`: búsqueda y validación desde terminal.
- `ejecutar_agente.py` y `evaluar_agente.py`: ejecución de reportes y evaluación local o con Gemini.
- `tests/`: pruebas unitarias y de integración local con el Runner de ADK, sesiones en memoria y un modelo simulado.

## Primera práctica (sin instalar dependencias)

Abre una terminal en la carpeta descomprimida, donde está este README. Ejecuta con Python 3:

    python3 probar.py
    python3 probar.py --buscar "¿Qué ocurre con la solicitud cuando no hay disponibilidad?"

El primer comando valida tres pares de archivos escritos a mano. El segundo recupera una síntesis del procedimiento 3, hoja 4, con su fuente y actividad. Para el caso 002, lee ejemplos/02_ari.json y luego ejemplos/02_esperado.json. La solicitud sigue abierta y la tarea propuesta busca verificar si hay fecha asignada o registro de espera. El motivo y la redacción pueden variar si los genera el modelo.

## Datos sintéticos del proyecto

La carpeta `datos_sinteticos/` contiene **500 pacientes, 10,000 citas, 3,000
solicitudes y 1,000 seguimientos** en JSON, con fecha de corte `2026-11-23`.
Incluye un manifiesto con cantidades, distribuciones y hashes. El diccionario de
campos, las reglas de generación y las instrucciones de integración están en
[datos_sinteticos/README.md](datos_sinteticos/README.md).

Los datos son enteramente ficticios, creados con un generador local de Python;
**no proceden de Synthea**. El uso de Synthea previsto en la propuesta sigue pendiente
si se conserva como requisito de entrega. Los datos tampoco sustituyen los 15 casos
de evaluación ni contienen los agentes de Ariadna y Nicolás.

    .venv/bin/python generar_datos.py --validar
    .venv/bin/python generar_datos.py --salida datos_sinteticos_copia

La segunda instrucción reproduce los datos con la misma semilla en un destino nuevo;
el generador no sobrescribe los archivos existentes.

## Ejecutar el agente de Google ADK

Desde esta misma carpeta, en macOS o Linux, con Python 3.11 o 3.12:

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    test -e .env || cp .env.example .env

Abre .env, escribe tu clave de Google en GOOGLE_API_KEY y selecciona en MODELO_GEMINI un modelo habilitado en tu cuenta. Carga las variables en esta terminal e inicia el agente:

    set -a
    source .env
    set +a
    adk run gestion_pendientes

Pega un reporte completo como un solo mensaje. En otra terminal puedes obtener la versión de una línea con este comando:

    python3 -c 'import json; print(json.dumps(json.load(open("ejemplos/02_ari.json")), ensure_ascii=False))'

Copia únicamente el objeto JSON de la respuesta a propuesta.json. Antes de pasarlo a Nicolás comprueba el formato y los identificadores:

    python3 probar.py --validar ejemplos/02_ari.json propuesta.json

Compara la decisión con ejemplos/02_esperado.json y revisa si la actividad citada respalda la acción. El validador comprueba estructura, evidencia y referencias conocidas; el sentido de la justificación se evalúa por separado.

## Integración con Ariadna y Nicolás

La interfaz pública es `await procesar_reporte(reporte)`, importada desde
`gestion_pendientes.servicio`. Devuelve un sobre v1 con `estado`, `propuesta`,
`error` y `auditoria`, además de versión e identificador de ejecución. Cada reporte
usa una sesión independiente, un límite predeterminado de seis llamadas al modelo
y 60 segundos de ejecución.

    .venv/bin/python ejecutar_agente.py ejemplos/02_ari.json
    .venv/bin/python evaluar_agente.py --modo contratos
    .venv/bin/python evaluar_agente.py --modo real --caso EVAL-001

El modo `contratos` no usa red y reproduce respuestas de referencia; el modo `real`
requiere Gemini y evalúa criterios sobre sus respuestas. No debe interpretarse una
simulación exitosa como validación del razonamiento del modelo.

[INTEGRACION.md](INTEGRACION.md) contiene el contrato, manejo de errores y ejemplos
para los compañeros. [evaluacion/README.md](evaluacion/README.md) describe los 15 casos,
la cobertura del manual y los criterios humanos pendientes.

## Validación durante la ejecución

El reporte requiere `id_caso`, `id_paciente`, `id_seguimiento`, `conclusion`,
`evidencia` y `datos_faltantes`. Los identificadores y la conclusión deben ser texto
no vacío; cada evidencia debe tener un `id` único y un `detalle` no vacío.
`datos_faltantes` es una lista de textos. Las listas pueden estar vacías.

Las propuestas requieren exactamente los ocho campos mostrados en los ejemplos.
No se aceptan identificadores numéricos, campos JSON repetidos, evidencia ajena al
reporte ni referencias desconocidas o duplicadas. Para `proponer_tarea` y
`cerrar_sin_pendiente` se requieren evidencia y referencias no vacías; solo una tarea
puede incluir una acción distinta de `null`.

Si el reporte no es válido, el agente devuelve `{"error": "reporte_invalido",
"motivo": "..."}` sin consultar Gemini. Este objeto es un error de entrada y no
debe enviarse a Nicolás como propuesta. Si la respuesta del modelo no es válida,
no se consultó el manual o se citan fragmentos no recuperados en ese turno, el
control devuelve una propuesta de `revision_humana` con los identificadores del
reporte y sin acción, evidencia ni referencias. La búsqueda se registra por turno,
para evitar reutilizar el sustento de otro caso.

En la interfaz pública esta sustitución lleva `estado: "revision_tecnica"`; una
revisión humana elegida por el modelo y validada lleva `estado: "ok"`. Los errores
de entrada o de ejecución entregan `propuesta: null`. Esta diferencia permite a
Nicolás separar incidencias técnicas de propuestas válidas pendientes de revisión.

Para integrar mediante ADK, consume únicamente eventos finales
(`event.is_final_response()`); los fragmentos de streaming y las llamadas de
herramientas son intermedios. La validación de terminal comprueba el catálogo,
pero no puede reconstruir qué fragmentos consultó el modelo; esa comprobación se
realiza en los callbacks durante la ejecución. Estos controles no evalúan la
corrección semántica de la decisión, que sigue requiriendo la revisión de Nicolás.

## Pruebas automatizadas

Desde la raíz del proyecto, con las dependencias instaladas en `.venv`:

    .venv/bin/python -m pip install -r requirements-test.txt
    .venv/bin/python -m unittest discover -v
    .venv/bin/python probar.py
    .venv/bin/python -m pip check
    .venv/bin/python evaluar_agente.py --modo contratos

Las pruebas no necesitan claves, no usan red, no modifican `.env` y no escriben en
la base de sesiones existente. Cubren entradas y salidas mal formadas, los tres
ejemplos, la búsqueda, la CLI desde otra carpeta, la configuración del modelo y
el ciclo real de herramientas y callbacks de ADK con respuestas simuladas.
Validan la integración local, no la calidad de las respuestas de Gemini ni la
disponibilidad de la API. Para esa comprobación se usa `evaluar_agente.py --modo real`
o `adk run` con la cuenta y el modelo configurados. Una importación directa de `agent.py` lee las variables
del proceso; carga `.env` en la terminal como se indica arriba si no usas la CLI de ADK.

Entorno comprobado en esta revisión: Python 3.14.2 y Google ADK 1.39.1. `requirements.txt`
fija esa versión, la misma que usan los agentes 1 y 3, porque los tres corren en un mismo
proceso. `MODELO_GEMINI` vacío usa `gemini-2.5-flash` y se
eliminan espacios alrededor del nombre configurado.

## Qué compartir con el equipo

- Ariadna recibe un ejemplo *_ari.json. Los identificadores de evidencia están separados del detalle para que Nicolás pueda consultar el registro por su id. Acuerden los nombres antes de integrar.
- Nicolás recibe un ejemplo *_esperado.json y el catálogo gestion_pendientes/manual.json para resolver las referencias. En producción de la demo recibirá la salida validada del agente. La aprobación y el registro corresponden a su módulo.
- El tercer ejemplo prueba una atención de otra especialidad sin vínculo comprobado. La revisión humana puede tener referencias vacías si el corpus no cubre la duda.

## Cómo ampliar la búsqueda

manual.json contiene síntesis verificadas de tres actividades del manual de 2023. Cada fragmento tiene un identificador, una actividad, un resumen y términos de búsqueda. La función buscar_procedimiento usa coincidencias de palabras y devuelve hasta dos resultados. El modelo elige qué consultar, interpreta la evidencia y decide la propuesta. Para incorporar otros procedimientos, extiende el catálogo para almacenar también procedimiento, sección y hoja por fragmento.

[Manual del INCMNSZ](https://www.incmnsz.mx/storage/app/media/planeacion/direcciondeMedicina/Procedimientos_Consulta_Externa_2023.pdf) · [Documentación de Google ADK](https://google.github.io/adk-docs/get-started/python/)
