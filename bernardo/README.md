# Agente de gestión de pendientes · Bernardo

## Estructura y alcance

Esta carpeta implementa el agente de Bernardo. Recibe un reporte JSON de Ariadna,
consulta un catálogo local y devuelve una propuesta para Nicolás. Los agentes de
Ariadna y Nicolás, la orquestación entre los tres y el registro de tareas no están
incluidos; los archivos de `ejemplos/` representan sus contratos de intercambio.

- `gestion_pendientes/agent.py`: agente de Google ADK y sus instrucciones.
- `gestion_pendientes/manual.py` y `manual.json`: búsqueda híbrida (términos y embeddings) y catálogo de tres actividades.
- `gestion_pendientes/rag_core.py` e `ingest.py`: embeddings e índice vectorial en ChromaDB (sección "Búsqueda en el manual").
- `gestion_pendientes/validacion.py`: validación compartida del reporte y la propuesta, sin dependencias externas.
- `gestion_pendientes/controles.py`: callbacks de ADK para validar la entrada, registrar las referencias consultadas y comprobar la respuesta final.
- `gestion_pendientes/servicio.py`: función pública asíncrona, sesiones aisladas, límites de ejecución y resultado con auditoría.
- `contratos/v1/` y `contratos/v2/`: esquemas JSON de reporte, propuesta y resultado de integración.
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
proceso. `MODELO_GEMINI` vacío usa `gemini-3.5-flash-lite`, el mismo valor por defecto de los
agentes 1 y 3, y se eliminan espacios alrededor del nombre configurado. El modelo se crea con
reintentos ante los errores 429 y 503 (4 intentos, espera inicial de 10 s) y con temperatura 0
(`_modelo` y `crear_agente` en `gestion_pendientes/agent.py`). Las pruebas también se corrieron el
1 de diciembre de 2026 con Python 3.12.16 y 3.10.12: 126 de 126 aprobadas.

## Qué compartir con el equipo

- Ariadna recibe un ejemplo *_ari.json. Los identificadores de evidencia están separados del detalle para que Nicolás pueda consultar el registro por su id. Acuerden los nombres antes de integrar.
- Nicolás recibe un ejemplo *_esperado.json y el catálogo gestion_pendientes/manual.json para resolver las referencias. En producción de la demo recibirá la salida validada del agente. La aprobación y el registro corresponden a su módulo.
- El tercer ejemplo prueba una atención de otra especialidad sin vínculo comprobado. La revisión humana puede tener referencias vacías si el corpus no cubre la duda.

## Búsqueda en el manual (RAG)

`buscar_procedimiento` es una búsqueda híbrida sobre los apartados de `manual.json`:

1. **Por términos.** Cuenta las palabras de la pregunta que aparecen en los términos y en el
   resumen de cada apartado (`_puntuados` en `manual.py`). Estos resultados van primero.
2. **Por significado.** Cada apartado tiene un embedding guardado en una colección de ChromaDB
   con distancia coseno (`rag_core.py`). Se usa para dos cosas. Si dos apartados empatan por
   términos, va antes el más cercano a la pregunta
   (`test_el_empate_por_terminos_lo_decide_la_cercania`). Si la búsqueda por términos deja
   lugares libres, se completan con los apartados más cercanos que superen una similitud mínima.
   Esto último sirve para preguntas que no comparten palabras con el apartado.

Devuelve hasta dos apartados. Cada uno indica cómo se encontró (`coincidencia`: `terminos` o
`semantica`), su `similitud` con la pregunta, las `acciones` que respalda y dónde está en el
manual (`procedimiento`, `seccion`, `hoja`, `pagina_pdf`). El campo `busqueda` de la respuesta
dice el modo usado, y queda en la auditoría de cada consulta.

La variable `EMBEDDINGS` elige el modelo de embeddings, igual que en el kit de clase:

| valor | modelo | requiere |
|---|---|---|
| `local` (por defecto) | `intfloat/multilingual-e5-small` | `sentence-transformers`; la primera vez descarga el modelo (unos 490 MB) |
| `gemini` | `gemini-embedding-001` | `GOOGLE_API_KEY`; una llamada a la API por búsqueda |
| `prueba` | vectores deterministas sin modelo | nada; solo para las pruebas automáticas |

El índice se guarda en `chroma_db/`, que Git ignora, y se reconstruye solo cuando cambian
`manual.json` o el tipo de embeddings. Conviene construirlo y probarlo antes de la primera corrida:

    .venv/bin/python ingest.py --probar "¿Qué ocurre con la solicitud cuando no hay disponibilidad?"

El comando imprime la similitud de cada apartado con la pregunta. La similitud mínima depende del
modelo de embeddings (`SIMILITUD_MINIMA` en `rag_core.py`: 0.85 para `local`, 0.70 para `gemini`)
y se puede cambiar con la variable de entorno `SIMILITUD_MINIMA`.

El valor de `local` se calibró el 1 de diciembre de 2026 con el modelo real y tres preguntas, en
macOS con Python 3.13:

| pregunta | P3-A1 | P3-A3 | P3-A4 | qué debe pasar |
|---|---|---|---|---|
| ¿Qué ocurre con la solicitud cuando no hay disponibilidad? | 0.8330 | 0.8615 | 0.8204 | P3-A3 es el apartado pertinente |
| hoja impresa con mis próximas consultas | 0.8757 | 0.8440 | 0.8736 | no comparte palabras con el catálogo; P3-A4 es el pertinente |
| receta de pastel de chocolate | 0.8117 | 0.8076 | 0.8332 | pregunta ajena al manual: no debe regresar nada |

La pregunta ajena llega a 0.8332 y el apartado pertinente menos parecido a 0.8615; 0.85 queda
entre los dos. En la segunda pregunta la búsqueda por términos no encuentra nada y la búsqueda
por significado regresa P3-A1 y P3-A4. Son solo tres preguntas y el margen es estrecho: este
modelo da similitudes altas incluso entre textos sin relación. El valor de `gemini` sigue sin
calibrar.

La tabla se midió con el catálogo de tres apartados. Ese mismo día el catálogo creció a diez
(sección "Catálogo del manual") y el valor 0.85 no se ha vuelto a medir. Hay que repetir las tres
preguntas con `ingest.py --probar` y subir `SIMILITUD_MINIMA` si la pregunta ajena al manual
supera el mínimo con algún apartado nuevo.

Una vez descargado, el modelo local se carga del disco sin consultar a Hugging Face (`_funcion` en
`rag_core.py`). Las pruebas usan `EMBEDDINGS=prueba` y comprueban la construcción del índice, su
persistencia en disco y la mezcla de resultados (`tests/test_rag.py`).

Si el índice no se puede usar (falta instalar `chromadb` o `sentence-transformers`, no hay modelo
o falla la API), la búsqueda sigue solo por términos y lo declara: `busqueda` trae
`{"modo": "terminos", "motivo": "..."}`. El agente no se queda sin herramienta. En ese caso no se
escribe nada en `chroma_db/`, y el fallo vale para todo el proceso: hay que volver a iniciarlo
después de corregir la causa.

## Acciones que puede proponer

En el contrato v2 la propuesta nombra una de tres acciones: `verificar_cita`,
`solicitar_informacion` o `canalizar_personal` (esta última con `area_destino`). Son las acciones
de la propuesta del proyecto y las que acepta el agente 3.

Una acción solo se admite si la respalda un apartado que el agente recuperó y citó. Cada apartado
de `manual.json` lista en `acciones` lo que respalda, y `validar_integrada` lo comprueba
(`validacion.py`). Desde el 1 de diciembre de 2026 las tres acciones tienen un apartado
(`tests/test_rag.py`, `test_las_tres_acciones_tienen_respaldo`):

| acción | apartado | qué dice el manual | tipo de respaldo |
|---|---|---|---|
| `verificar_cita` | P3-A3 | Recepción verifica la disponibilidad por fecha y especialidad; sin cupo, la persona queda en lista de espera | directo: el manual describe esa verificación |
| `solicitar_informacion` | P4-A2 | Recepción registra la asistencia en el sistema informático | por puesto responsable: el manual dice quién captura el dato, no qué hacer si falta |
| `solicitar_informacion` | P5-A3 | si a una solicitud de información clínica le faltan datos, se le piden a la persona | directo para las solicitudes del procedimiento 5; por analogía para una cita |
| `canalizar_personal` | P3-POL9 | Recepción programa la cita en la consulta de reingreso | por puesto responsable: el manual dice quién programa el regreso, no quién busca a la persona |

El respaldo por puesto responsable es una decisión de diseño del equipo, no una instrucción del
manual. El manual no tiene un procedimiento para la inasistencia: solo dice que la cita se cancela
al exceder la tolerancia de 15 minutos (P4-POL6) y que la solicitud de reingreso es para quien fue
dado de alta o dejó de asistir más de 18 meses (P4-G73). Cada apartado con este tipo de respaldo
lo dice en su campo `nota`. El agente recibe la nota junto con el apartado, y el agente 3 se la
muestra a la persona antes de aprobar. Para volver al criterio estricto basta quitar la acción
del campo `acciones` de ese apartado: el agente debe elegir `revision_humana` y el validador
rechaza la propuesta si no lo hace (`test_sin_apartado_que_la_respalde_la_accion_se_rechaza`).

Para habilitar otra acción no hay que cambiar código: se agrega al catálogo un apartado
verificado contra el manual, con esa acción en `acciones`
(`test_un_apartado_nuevo_habilita_la_accion_sin_cambiar_codigo`). Las instrucciones del agente
incluyen la lista de acciones con respaldo, que se arma al crear el agente a partir de
`manual.json` (`acciones_respaldadas` en `agent.py`). Esa lista ayuda al modelo; el control es el
validador.

## Catálogo del manual

`manual.json` tiene diez apartados del Manual de Procedimientos del Departamento de Consulta
Externa (código M.P./0.2.3.1, revisión 02, emitido el 18 de septiembre de 2023). Cada resumen es
una síntesis, no una cita textual. Los diez se compararon el 1 de diciembre de 2026 con la imagen
de la página, porque el PDF es un escaneo sin texto seleccionable. `hoja` es el número que trae
el encabezado del procedimiento y `pagina_pdf` es la página del archivo.

| id | dónde está | página del PDF | qué resume | acciones |
|---|---|---|---|---|
| P3-A1 | procedimiento 3, sección 4.0, actividad 1, hoja 4 | 75 | Recepción recibe las solicitudes | ninguna |
| P3-A3 | procedimiento 3, sección 4.0, actividad 3, hoja 4 | 75 | disponibilidad y lista de espera | `verificar_cita` |
| P3-A4 | procedimiento 3, sección 4.0, actividad 4, hoja 4 | 75 | entrega del itinerario | ninguna |
| P3-POL9 | procedimiento 3, sección 3.0, política 9, hoja 3 | 74 | cita en la consulta de reingreso | `canalizar_personal` |
| P4-POL6 | procedimiento 4, sección 3.0, política 6, hoja 2 | 95 | cancelación de la cita al exceder 15 minutos de tolerancia | ninguna |
| P4-POL14 | procedimiento 4, sección 3.0, política 14 del apartado de reingreso, hoja 3 | 96 | el médico decide si la persona retoma su atención | ninguna |
| P4-A2 | procedimiento 4, sección 4.0, actividad 2, hoja 4 | 97 | registro de la asistencia | `solicitar_informacion` |
| P4-A8 | procedimiento 4, sección 4.0, actividad 8, hoja 4 | 97 | el médico solicita la cita subsecuente o la interconsulta | ninguna |
| P4-G73 | procedimiento 4, sección 7.0, glosario 7.3, hoja 7 | 100 | definición de solicitud de reingreso | ninguna |
| P5-A3 | procedimiento 5, sección 4.1, actividad 3, hoja 5 | 108 | datos faltantes de una solicitud | `solicitar_informacion` |

Lo que el manual no dice, según esa lectura:

- No describe qué hacer cuando una persona falta a su cita, ni quién debe buscarla.
- La política 9 del procedimiento 3 dice "menor a 18 meses" y el glosario 7.3 del procedimiento 4
  dice "más de 18 meses". El catálogo conserva los dos textos como están.
- "Trabajo Social" no aparece en los procedimientos 3, 4 y 5. Esta búsqueda se hizo sobre el
  texto reconocido del escaneo, que puede tener errores.

Campos de cada apartado: `id`, `procedimiento`, `seccion`, `hoja`, `pagina_pdf`, uno de
`actividad`, `politica` o `glosario`, `resumen`, `terminos` (palabras de búsqueda), `acciones` y,
si hace falta, `nota`. La nota es un comentario del equipo sobre el alcance del apartado; no es
texto del manual. `tests/test_rag.py` (`CatalogoTests`) comprueba que cada apartado traiga su
ubicación.

## Cómo ampliar la búsqueda

El modelo elige qué consultar, interpreta la evidencia y decide la propuesta. Para agregar un
apartado, escribe su resumen a partir del PDF, anota su ubicación y lista en `acciones` solo lo
que el apartado respalda. El índice vectorial se reconstruye solo al cambiar el catálogo. Después
de un cambio conviene repetir las preguntas de calibración con `ingest.py --probar`.

[Manual del INCMNSZ](https://www.incmnsz.mx/storage/app/media/planeacion/direcciondeMedicina/Procedimientos_Consulta_Externa_2023.pdf) · [Documentación de Google ADK](https://google.github.io/adk-docs/get-started/python/)
