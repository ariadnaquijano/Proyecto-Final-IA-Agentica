# Agente 1 de revision de seguimiento

Este modulo implementa la parte de Ariadna con Google ADK. Recibe un caso identificado por
paciente y seguimiento, consulta la base sintetica en modo de solo lectura y devuelve el reporte
JSON que acepta `bernardo/gestion_pendientes/servicio.py`.

## Estado comprobado

- Google ADK fijado en `1.39.1`.
- Base principal: `datos_proyecto.zip`, tabla SQLite con fecha de corte `2026-11-20`.
- Doce pruebas locales aprobadas: consultas, permisos, siete escenarios de seguridad y
  comportamiento, contrato de Bernardo y recorrido ADK Ariadna -> Bernardo con modelos simulados.
- `pip check` y compilacion de Python aprobados.
- No se ejecuto Gemini porque no hay credenciales locales. No hay resultados de calidad, tokens o
  latencia de un modelo real y no se afirma lo contrario.
- La evaluacion real de 15 casos y sus dos corridas esta preparada, pero pendiente de autenticacion.

## Diagnostico del repositorio

La propuesta aprobada separa investigacion, propuesta y verificacion. Bernardo ya implemento
`procesar_reporte`, su contrato v1 y pruebas con ADK 1.x. Nicolas implemento la revision y la
aprobacion humana con ADK 2.10.0, pero su entrada no coincide con la salida actual de Bernardo.

Hay dos conjuntos de datos. `bernardo/datos_sinteticos/` es un conjunto JSON independiente que
Bernardo usa para ejemplos. El conjunto principal del equipo esta en `datos_proyecto.zip` y contiene
datos generados a partir de 500 pacientes de Synthea:

| Tabla | Filas | Relacion relevante |
|---|---:|---|
| `pacientes` | 500 | `id_paciente` es la raiz. |
| `seguimientos` | 532 | Cada fila pertenece a un paciente y a un servicio. |
| `citas` | 10,062 | Puede apuntar a un seguimiento; `id_cita_origen` liga una reprogramacion. |
| `solicitudes` | 3,000 | Liga paciente, seguimiento, cita origen y, si existe, cita asignada. |
| `antecedentes` | 45,042 | Atenciones del paciente; no todas prueban continuidad del seguimiento objetivo. |
| `tareas` | 59 | Las usa el Agente 3; el Agente 1 no las consulta ni escribe. |

Una cita o solicitud solo pertenece al caso si coinciden `id_paciente` e `id_seguimiento`. Un
antecedente pertenece al paciente, pero su servicio y fecha deben compararse con el seguimiento.
Una cita de otro servicio no resuelve el seguimiento investigado.

## Arquitectura

Se usa un `Agent` de ADK con seis herramientas Python, callbacks de control y una frontera de
servicio asincrona. No hace falta un subagente adicional para este rol.

1. `validacion.py` acepta solo `id_caso`, `id_paciente` e `id_seguimiento`.
2. `preparar_caso` verifica en SQLite que el paciente existe y que el seguimiento le pertenece.
3. El caso queda en el estado de esa sesion. Las herramientas no reciben un paciente arbitrario, de
   modo que el modelo no puede cambiar de persona durante la investigacion.
4. El agente consulta siempre contexto y citas. Despues decide si necesita solicitudes, atenciones,
   citas de otros servicios o un registro ligado por id.
5. SQLite se abre con `mode=ro`, `immutable=1` y `PRAGMA query_only=ON`. Todas las consultas son
   `SELECT` parametrizados.
6. El callback final exige JSON puro, ids iguales a la entrada y evidencia realmente consultada.
   El detalle de cada evidencia se reconstruye desde la instantanea de SQLite; no se conserva texto
   inventado por el modelo ni instrucciones incrustadas en descripciones.
7. `investigar_caso` devuelve reporte, errores y auditoria. Solo un resultado con `estado == "ok"`
   puede pasar al servicio de Bernardo.

La division entre codigo y agente es deliberada. Python valida identificadores, relaciones, fechas,
permisos y trazabilidad. El LLM decide que consultar despues y como interpretar registros ambiguos.
No hay un clasificador determinista oculto en las herramientas.

## Herramientas y permisos

| Herramienta | Lectura | Restriccion |
|---|---|---|
| `consultar_contexto` | Paciente, seguimiento y fecha de corte. | Solo el caso de la sesion. |
| `consultar_citas` | Citas del seguimiento objetivo. | No recibe ids externos. |
| `consultar_solicitudes` | Solicitudes y vinculos de citas. | Solo el seguimiento objetivo. |
| `consultar_atenciones` | Antecedentes desde una fecha y servicio opcional. | Solo el paciente; maximo 40. |
| `consultar_citas_del_paciente` | Citas recientes del mismo paciente. | Marca si cada cita es ajena al seguimiento. |
| `consultar_registro` | Una cita, solicitud o antecedente por id. | Rechaza y oculta registros de otro paciente. |

Ninguna herramienta tiene `INSERT`, `UPDATE`, `DELETE`, acceso a tareas o aprobacion humana. El
agente tampoco puede abrir `evaluacion/casos_prueba.json` ni `verdad_seguimientos.csv`.

## Entrada y salida

Entrada:

```json
{
  "id_caso": "CASO-C04",
  "id_paciente": "P-0008",
  "id_seguimiento": "SEG-0009"
}
```

Reporte para Bernardo:

```json
{
  "id_caso": "CASO-C04",
  "id_paciente": "P-0008",
  "id_seguimiento": "SEG-0009",
  "conclusion": "reprogramacion",
  "evidencia": [
    {"id": "CIT-09572", "detalle": "Detalle derivado del registro consultado"}
  ],
  "datos_faltantes": []
}
```

La frontera publica es:

```python
from agente_seguimiento.servicio import investigar_caso

resultado = await investigar_caso(caso)
reporte = resultado["reporte"] if resultado["estado"] == "ok" else None
```

Para ejecutar ambos modulos:

```python
from agente_seguimiento.integracion import investigar_y_entregar_a_bernardo

resultado = await investigar_y_entregar_a_bernardo(caso)
```

## Instalacion

Se recomienda Python 3.11 o 3.12. En PowerShell, desde la raiz:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r agente_seguimiento\requirements.txt
Copy-Item agente_seguimiento\.env.example agente_seguimiento\.env
```

No agregues `.env` al repositorio.

### Autenticacion con Vertex AI

Usa un proyecto institucional existente; este flujo no crea proyectos ni cambia facturacion.

1. Instala Google Cloud CLI si no esta instalado.
2. Inicia sesion y crea Application Default Credentials:

```powershell
gcloud auth login
gcloud auth application-default login
gcloud config set project ID_DEL_PROYECTO_EXISTENTE
```

3. Confirma con el administrador que Vertex AI API ya esta habilitada y que tu cuenta tiene permiso
   para usar modelos. Si no lo esta, pide que la habiliten; no la habilites ni cambies facturacion sin
   autorizacion del equipo.
4. En `agente_seguimiento/.env` configura:

```dotenv
GOOGLE_GENAI_USE_VERTEXAI=TRUE
GOOGLE_CLOUD_PROJECT=ID_DEL_PROYECTO_EXISTENTE
GOOGLE_CLOUD_LOCATION=us-central1
MODELO_GEMINI=gemini-2.5-flash
```

### Alternativa con Google AI Studio

```dotenv
GOOGLE_GENAI_USE_VERTEXAI=FALSE
GOOGLE_API_KEY=tu_clave
MODELO_GEMINI=gemini-2.5-flash
```

La clave debe quedar solo en `.env`. La documentacion oficial de autenticacion de ADK esta en
<https://adk.dev/> y la autenticacion local de Google Cloud en
<https://cloud.google.com/docs/authentication/provide-credentials-adc>.

## Ejecucion

CLI con sobre de auditoria:

```powershell
.\.venv\Scripts\python.exe ejecutar_agente1.py agente_seguimiento\ejemplos\caso_c04.json
```

Entrega directa a Bernardo; hace una llamada de modelo para cada agente:

```powershell
.\.venv\Scripts\python.exe ejecutar_agente1.py agente_seguimiento\ejemplos\caso_c05.json --bernardo
```

ADK interactivo:

```powershell
.\.venv\Scripts\adk.exe run agente_seguimiento
```

ADK Web desde la raiz, con sesiones en memoria:

```powershell
.\.venv\Scripts\adk.exe web --session_service_uri=memory:// .
```

En la interfaz selecciona `agente_seguimiento` y pega el objeto JSON del caso.

## Pruebas y evaluacion

Pruebas locales sin Gemini:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s agente_seguimiento\tests -v
.\.venv\Scripts\python.exe -m pip check
```

Las pruebas con `ModeloGuion` recorren el Runner real de ADK, herramientas y callbacks, pero sus
respuestas estan escritas a mano. Prueban integracion y controles, no la calidad de Gemini.

Primera corrida real de los mismos 15 casos:

```powershell
.\.venv\Scripts\python.exe evaluar_agente1.py --salida agente_seguimiento\resultados\corrida1.json
```

Despues del diagnostico, realiza un solo cambio controlado y corre:

```powershell
.\.venv\Scripts\python.exe evaluar_agente1.py --salida agente_seguimiento\resultados\corrida2.json
```

El evaluador lee la verdad en su propio proceso, pero solo envia los tres identificadores al agente.
Nunca sobrescribe resultados. Revisa manualmente las trazas y conserva una copia curada sin secretos.

## Problemas de integracion pendientes

1. Bernardo fija `google-adk>=1.18,<2` y Nicolas `google-adk==2.10.0`. No existe una version que
   satisfaga ambos archivos. Este modulo usa 1.39.1 para integrarse primero con Bernardo.
2. Bernardo produce `accion_propuesta`, evidencia como ids y `referencias` como lista. Nicolas espera
   `accion`, `registro_objetivo`, evidencia como objetos `{tipo,id}` y `referencia_manual` como objeto.
   Tambien usa `cerrar_sin_tarea`, mientras Bernardo usa `cerrar_sin_pendiente`.
3. Nicolas espera una carpeta `datos_proyecto/` extraida. Este agente puede leer directamente el ZIP.
4. El conjunto JSON de Bernardo y la base del ZIP tienen prefijos y contenidos distintos; no deben
   combinarse por posicion.

La solucion minima es acordar un contrato v1 unico Bernardo -> Nicolas y un solo major de ADK, o
ejecutar Nicolas en un entorno separado con un adaptador explicito. No se modifico codigo ajeno.
