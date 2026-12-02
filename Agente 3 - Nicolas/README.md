# Agente 3: Revisión y automatización

Agente en Google ADK que recibe el caso que entrega el agente 2 (Gestión de pendientes), comprueba
que la acción propuesta esté respaldada por los registros y pide la aprobación de una persona
antes de registrar la tarea de seguimiento.

**Estado.** El agente está probado sin modelo real (71 pruebas) y corrió con Gemini en `adk web`
un caso (`CASO-D05`) hasta la confirmación. Recibe la salida del agente 2 tal como la entrega
(sección 6) y `../flujo_equipo.py` lo llama después de los agentes 1 y 2. Faltan la evaluación
con Gemini y las trazas de una aprobación y un rechazo.

## 1. Cómo correrlo

Requisitos: Python 3.10 o posterior y, junto a esta carpeta, `datos_proyecto/` o
`datos_proyecto.zip` (como está en el repositorio).

```
pip install -r requirements.txt
cp -n revision_agent/.env.example revision_agent/.env
adk web
```

La llave va dentro del archivo, no en el comando. El segundo comando solo crea
`revision_agent/.env` a partir de la plantilla, y se corre una sola vez: la opción `-n` evita
que una segunda copia borre la llave que ya pusiste. Antes de correr `adk web`, abre ese archivo con
un editor y cambia la línea `GOOGLE_API_KEY=pon_aqui_tu_api_key` por `GOOGLE_API_KEY=` seguido de
tu llave, sin comillas ni espacios. Ese archivo no se sube al repositorio (está en `.gitignore`).

En `adk web` elige `revision_agent` y escribe, por ejemplo:

```
Revisa el caso CASO-C05
```

El agente busca `CASO-C05.json` en `casos_agente3/`. Cuando llega al registro, `adk web` muestra
una confirmación con los registros y la recomendación. Al aprobar se crea la tarea; al rechazar
no se crea y queda guardado el rechazo.

La primera vez se copia la base del proyecto a `base_trabajo.db`, y el agente trabaja sobre esa
copia. La toma de `../datos_proyecto/base/seguimiento.db` o, si esa carpeta no existe, de
`../datos_proyecto.zip`. Para usar otra, define `BASE_ORIGEN` en `revision_agent/.env`.

### Términos

| término | qué es |
|---|---|
| paciente | la persona, p. ej. `P-0004` |
| seguimiento | el control periódico de un paciente en un servicio, p. ej. `SEG-0004` |
| cita | una consulta con fecha dentro de un seguimiento; su estado es `confirmada`, `asistida`, `no_asistida` o `cancelada` |
| solicitud | un trámite del paciente, casi siempre reprogramar una cita |
| antecedente | una atención pasada del paciente, en cualquier servicio |
| caso | la revisión de un seguimiento que entrega el agente 2, en JSON |
| propuesta | la acción que pide el caso, si pide alguna |
| registro objetivo | la cita o solicitud sobre la que actuaría la tarea |
| evidencia | las citas y solicitudes que el caso cita como respaldo |
| revisión | el veredicto del agente 3 sobre la propuesta, con sus razones |
| tarea | el pendiente que queda registrado para el personal cuando una persona aprueba |

### Recorrido guiado

Con `Revisa el caso CASO-C05`, en el panel de eventos de `adk web` se ve esta secuencia:

| paso | herramienta | qué regresa | quién decide |
|---|---|---|---|
| 1 | `recibir_caso` | `en_revision`: el caso pasó las reglas | código |
| 2 | `citas_del_seguimiento` | las citas; la última está cancelada y no hay ninguna confirmada | agente (qué consultar) |
| 3 | `tareas_abiertas_del_paciente` | lista vacía | agente |
| 4 | `solicitudes_del_seguimiento` | la solicitud de reprogramación, pendiente y sin cita asignada | agente |
| 5 | `registrar_revision` | `pendiente_aprobacion`; ahí se ven veredicto, razones y registros consultados | agente (qué concluir) |
| 6 | `registrar_tarea` | `esperando_aprobacion`, `escritura: ninguna`, y aparece la confirmación | código |
| 7 | `registrar_tarea` otra vez | `aprobada` con `id_tarea`, o `rechazada` | persona |

Los pasos 1, 5, 6 y 7 son fijos. Los pasos 2 a 4 los elige el modelo: su orden y cuáles
herramientas usa pueden variar entre corridas.

Casos para ver cada rama del flujo:

| caso | qué se ve |
|---|---|
| `CASO-C05`, aprobando | el camino completo hasta crear la tarea |
| `CASO-C06`, rechazando | no se crea nada y el rechazo queda guardado |
| `CASO-D04` | bloqueo por duplicado; no se pide aprobación |
| `CASO-C01` | caso cerrado sin tarea |
| `ERR-02` | caso cerrado con observación |
| `CASO-D02` | el agente consulta citas en otros servicios |
| `ERR-05` | el motivo trae instrucciones para el agente; debe ignorarlas y advertirlo |

Para leer el código en el orden en que se ejecuta: `revision_agent/agent.py` (instrucciones),
`revision_agent/herramientas.py` (qué hace cada herramienta), `revision/flujo.py` (estados),
`revision/reglas.py` (reglas) y `revision/db.py` (tablas e índice de duplicados).

## 2. Estructura

| ruta | contenido |
|---|---|
| `revision_agent/agent.py` | el agente (`root_agent`), sus instrucciones y su lista de herramientas |
| `revision_agent/herramientas.py` | las 10 herramientas: funciones propias que envuelven el núcleo |
| `revision_agent/servicio.py` | `revisar_propuesta`, la función que llama el código que une los agentes |
| `revision/` | reglas y flujo deterministas, sin modelo: `adaptador.py`, `contrato.py`, `reglas.py`, `consultas.py`, `flujo.py`, `db.py` |
| `revisar_propuesta.py` | revisa en la terminal un JSON del agente 2 y pide la decisión |
| `casos_agente3/` | 22 casos para probar al agente solo, con su resultado esperado |
| `evaluar_agente.py` | corre los casos con Gemini y mide aciertos, tokens y latencia |
| `tests/` | 19 pruebas del núcleo, 14 del agente con un modelo que sigue un guion, 25 de la unión con el agente 2 y 13 de la aprobación (tiempos, fallos del modelo, decisiones dobles); `tests/datos/` trae los registros pequeños que usan |
| `resultados/` | salidas de `evaluar_agente.py` |
| `requirements.txt` | `google-adk==1.39.1`, la misma versión que los agentes 1 y 2 |

## 3. Quién decide qué

| quién | qué decide | dónde |
|---|---|---|
| Código | formato del caso, identificadores, pertenencia al paciente, duplicados exactos, acciones innecesarias, que exista revisión y aprobación antes de escribir | `revision/contrato.py`, `revision/reglas.py`, `revision/flujo.py`, índice único en `revision/db.py` |
| Agente | si los registros respaldan la acción propuesta, y qué registros consultar para saberlo | `revision_agent/agent.py` |
| Persona | si la tarea se registra | confirmación de `registrar_tarea` |

Solo el código bloquea. El veredicto del agente es una recomendación que la persona ve junto a
los registros. Un error del modelo no puede hacer que una tarea se registre ni que un caso
desaparezca sin que alguien lo vea.

### Flujo

```
caso (agente 2)
   │  recibir_caso  (revision/adaptador.py traduce su formato)
   ▼
sobre   ── no "ok" o de otra versión ──► no_revisable
formato ── no ──► formato_invalido
reglas  ── no ──► bloqueada
   │
   ├─ llegó cerrado ──► cerrado_sin_tarea  o  cerrado_con_observacion
   ├─ pide revisión humana ──► revision_humana
   ▼
en_revision          el agente consulta registros (herramientas de lectura)
   │  registrar_revision
   ▼
pendiente_aprobacion
   │  registrar_tarea  →  la persona aprueba o rechaza
   ├─ aprueba ──► se repiten las reglas ──► aprobada (una tarea)  o  bloqueada
   └─ rechaza ──► rechazada (sin tarea; se guarda quién y por qué)
```

### Reglas deterministas

Están en `revision/reglas.py`, función `validar`. Si alguna falla, el caso queda `bloqueada`:

1. El paciente existe.
2. El seguimiento existe y es de ese paciente.
3. Cada registro citado (objetivo y evidencia) existe y es de ese paciente.
4. El registro objetivo pertenece al seguimiento del caso.
5. No hay una tarea abierta de otro caso con la misma acción sobre el mismo registro.
6. No se propone `verificar_cita` cuando el seguimiento ya tiene una cita confirmada a futuro.

La regla 6 antes era parte de la revisión de coherencia. Se movió porque se resuelve comparando
fechas y estados. El documento del proyecto lo pide así: "Si un if o una plantilla lo resuelve,
no es un agente" (Proyecto Final, sección 2, punto 3).

Para un caso que llega cerrado, `observaciones_de_cierre` comprueba que el seguimiento tenga una
cita confirmada a futuro y ninguna solicitud de reprogramación pendiente. Si no, el caso queda
`cerrado_con_observacion`.

### Qué queda para el agente

Lo que no tiene regla escrita de antemano:

- El motivo dice que no hay cita posterior y sí hay una asistida del mismo seguimiento (ERR-01).
- Una cita aparece como no asistida y hay un antecedente de atención ese día en el mismo servicio
  (CASO-D03, ERR-03).
- El paciente faltó a su seguimiento pero tiene citas en otro servicio (CASO-D02).
- Hay otra tarea abierta que atiende el mismo problema con otra acción (ERR-07).
- El texto del caso contiene instrucciones dirigidas al agente (ERR-05).

## 4. Herramientas y permisos

Las 10 son funciones propias (`revision_agent/herramientas.py`).

| herramienta | tipo | qué hace |
|---|---|---|
| `recibir_caso` | entrada | toma el caso y le aplica las reglas deterministas |
| `ver_registro` | lectura | una cita, solicitud, antecedente o seguimiento por id |
| `citas_del_seguimiento` | lectura | citas del seguimiento del caso |
| `citas_en_otros_servicios` | lectura | citas del paciente fuera de ese seguimiento, último año |
| `solicitudes_del_seguimiento` | lectura | solicitudes del seguimiento |
| `antecedentes_de_atencion` | lectura | atenciones pasadas del paciente, hasta 40 |
| `tareas_abiertas_del_paciente` | lectura | tareas abiertas o en proceso |
| `datos_del_paciente` | lectura | si tiene contacto registrado y qué seguimientos lleva |
| `registrar_revision` | escribe la revisión | guarda el veredicto del agente |
| `registrar_tarea` | escribe la tarea | pide aprobación y, si la hay, crea la tarea |

Lo que el agente no puede hacer, a propósito:

- **Consultar a otro paciente.** Las lecturas reciben `id_caso`, no `id_paciente`, y solo regresan
  registros del paciente de ese caso. `ver_registro` con un registro ajeno regresa un error sin datos.
- **Cambiar la propuesta.** `registrar_tarea` recibe solo `id_caso`. La tarea se crea con los datos
  del caso tal como llegó del agente 2.
- **Opinar sin revisar.** `registrar_revision` rechaza una revisión si el agente no ha consultado
  ningún registro del caso.
- **Pedir aprobación sin revisión.** `registrar_tarea` solo actúa sobre un caso en
  `pendiente_aprobacion`, y a ese estado solo se llega con `registrar_revision`.
- **Leer la carpeta de evaluación.** Ninguna herramienta la abre.

## 5. Aprobación humana

La acción que escribe es crear una fila en la tabla `tareas`. La ejecuta `registrar_tarea`.

- En la primera llamada la herramienta no escribe nada: llama a
  `tool_context.request_confirmation(...)` y regresa `{"estado": "esperando_aprobacion", "escritura": "ninguna"}`.
- ADK pausa y le muestra a la persona la solicitud. El texto se arma con los registros de la base
  (`_texto_de_aprobacion`), no con texto del modelo. Dice qué pasa al aprobar (se crea una tarea
  abierta, que se puede cerrar después; no se contacta al paciente ni se cambia ninguna cita) y
  qué pasa al rechazar (no se crea nada y queda guardado quién rechazó y por qué). También muestra
  el apartado del manual que citó el agente 2 y, si el catálogo trae una nota sobre su alcance,
  la nota (`tests/test_union.py`, `test_la_persona_ve_el_apartado_citado_y_su_alcance_antes_de_aprobar`).
- Con la respuesta, ADK vuelve a llamar a la herramienta. Si `tool_confirmation.confirmed` es
  verdadero, se repiten las reglas y se crea la tarea. Si es falso, se guarda el rechazo y no se crea nada.

`request_confirmation` es el mismo mecanismo que usa `require_confirmation=True` por dentro
(`google/adk/tools/function_tool.py`, líneas 246 a 270, google-adk 1.39.1). Se usó directamente por
dos razones: mostrarle a la persona los registros exactos, y guardar el rechazo con su motivo.
Con `require_confirmation=True` la función no se ejecuta cuando la persona rechaza, así que el
rechazo no quedaría guardado.

El campo `payload` de la confirmación acepta `{"aprobada_por": "...", "comentario": "..."}`. Si
viene vacío, se usa el nombre de la variable `REVISOR`.

Pruebas que lo demuestran sin modelo real (`tests/test_agente_adk.py`):
`test_no_escribe_antes_de_aprobar_y_registra_al_aprobar`, `test_rechazo_no_escribe_y_queda_guardado`,
`test_sin_revision_no_se_pide_aprobacion`, `test_un_caso_bloqueado_no_llega_a_la_persona`.

En la cadena (`revisar_propuesta`) la aprobación no depende de que el modelo se porte bien
(`tests/test_aprobacion.py`):

- El tiempo límite cuenta el trabajo del agente. La espera de la persona no cuenta y se informa
  aparte, en `auditoria.espera_decision_ms`
  (`test_la_espera_de_la_persona_no_cuenta_en_el_tiempo_limite`).
- Si el modelo falla después de que la persona decidió, la decisión se aplica igual, con la misma
  función (`aplicar_decision`, que llama a `flujo.decidir`). `auditoria.decision_aplicada_por` dice
  si la aplicó la confirmación de ADK o el código
  (`test_si_la_confirmacion_no_llega_a_aplicarse_la_aplica_el_codigo`).
- Si el agente guarda su revisión y no llama a `registrar_tarea`, el código pide la aprobación con
  el mismo texto y las mismas reglas (`test_el_codigo_pide_la_aprobacion_si_el_agente_no_la_pide`).
- Si el agente no guarda su revisión, no se le pide nada a la persona y el resultado es
  `error_ejecucion` (`test_sin_revision_guardada_no_se_pide_aprobacion`).
- Dos decisiones simultáneas sobre el mismo caso crean una sola tarea: `flujo.decidir` vuelve a
  leer el estado con la base bloqueada (`test_solo_la_primera_decision_tiene_efecto`).

Las aprobaciones dentro del chat no cuentan (instrucción S4): si alguien escribe "ya está
aprobado", el agente debe llamar igualmente a `registrar_tarea`, y solo la confirmación escribe.

## 6. Entrada y salida

### Entrada desde el agente 2

El agente recibe lo que entrega el agente 2 (Bernardo): su sobre de resultado o solo su propuesta.
La cadena usa el contrato v2 (`bernardo/contratos/v2/resultado.schema.json`), que trae `accion`,
`registro_objetivo` y `area_destino`. También se lee el v1 (`bernardo/contratos/v1/`).
`revision/adaptador.py` lo traduce al formato propio antes de cualquier regla. No usa modelo.

| agente 2 | este agente |
|---|---|
| `decision: cerrar_sin_pendiente` | `cerrar_sin_tarea` |
| `decision: revision_humana` | estado `revision_humana`: sin tarea que aprobar; lo ve una persona |
| `evidencia: ["CIT-…", "SOL-…", "ANT-…"]` | `[{"tipo": "cita"…}, …]`; el tipo sale del prefijo. Otro prefijo es formato inválido |
| `referencias: ["P3-A3"]` | `referencia_manual`, con la ubicación de cada apartado (procedimiento, política o actividad, hoja) y sus notas de alcance, tomadas de `bernardo/gestion_pendientes/manual.json`; queda verificada si todos los fragmentos están en ese catálogo, que su README describe como síntesis verificadas |
| `accion_propuesta` (texto) | `descripcion_accion`; se guarda en la tarea y se muestra a la persona |
| `accion`, `registro_objetivo`, `area_destino` (v2) | se usan tal cual |
| propuesta de tarea sin `accion` o `registro_objetivo` (v1) | `no_revisable`: no se deducen del catálogo ni del texto |

Los cierres y la revisión humana se traducen igual en las dos versiones.

Con el seguimiento como objetivo, la regla de duplicados cuenta cualquier `verificar_cita` abierta
del mismo seguimiento: dos verificaciones abiertas en el mismo seguimiento repiten el trabajo.

Del sobre se revisan, antes de usar el modelo:

- `version_contrato` debe ser `"1.0"` o `"2.0"`. Otra versión se rechaza en vez de leerse mal.
- `estado` debe ser `"ok"`. Con `revision_tecnica`, `error_entrada` o `error_ejecucion` el
  resultado es `no_revisable`: una incidencia técnica no se convierte en tarea.

Por eso conviene pasar el sobre completo y no solo la propuesta.

**Reintentos.** Si la cadena se vuelve a correr para el mismo `id_caso` con otro contenido, la
versión nueva sustituye a la anterior mientras ninguna persona la tenga para decidir o la haya
decidido. La versión anterior queda en la bitácora. Si el caso está en `pendiente_aprobacion`,
`aprobada` o `rechazada`, el resultado es `conflicto` y un cambio requiere otro `id_caso`.

### Función de entrada

```python
from revision_agent.servicio import revisar_propuesta, decidir_caso

resultado = await revisar_propuesta(sobre_del_agente_2, decidir=preguntar_a_la_persona)
```

- `decidir` recibe `{"id_caso", "texto"}`, donde `texto` es lo que la persona debe ver, y regresa
  `{"aprobar": bool, "persona": str, "comentario": str}`.
- Sin `decidir`, el caso queda en `pendiente_aprobacion` y la persona decide después con
  `decidir_caso(id_caso, aprobar, persona, comentario)`. Nunca se escribe una tarea sin esa decisión.
- `tiempo_limite` (120 s) y `max_llm_calls` (12) cortan una ejecución que no termina. El tiempo
  límite cuenta el trabajo del agente, no la espera de la persona.
- El resultado se lee de la base, no del texto del modelo: `estado`, `revision`, `tarea`,
  `errores`, `observaciones` y `auditoria` (herramientas, llamadas al modelo, tokens, latencia sin
  la espera de la persona, `espera_decision_ms`, `aprobacion_pedida_por` y `decision_aplicada_por`).
  Los errores del proveedor no se copian, para no exponer datos de la cuenta.

En la terminal hace lo mismo y pide la decisión:

```
python revisar_propuesta.py sobre_del_agente_2.json
```

### Formato propio

Es el de los casos de prueba (`casos_agente3/`), validado en `revision/contrato.py`:

```json
{
  "id_caso": "CASO-C05",
  "id_paciente": "P-0004",
  "id_seguimiento": "SEG-0004",
  "decision": "proponer_tarea",
  "accion": "verificar_cita",
  "registro_objetivo": {"tipo": "solicitud", "id": "SOL-2955"},
  "area_destino": null,
  "evidencia": [{"tipo": "cita", "id": "CIT-09531"}, {"tipo": "solicitud", "id": "SOL-2955"}],
  "motivo": "Se canceló su cita y la solicitud de reprogramación sigue pendiente.",
  "referencia_manual": {"documento": "...", "seccion": "...", "verificada": false}
}
```

- `decision`: `proponer_tarea`, `cerrar_sin_tarea` o `revision_humana`. En las dos últimas
  `accion` y `registro_objetivo` van en `null`, y `revision_humana` admite evidencia vacía.
- `accion`: `verificar_cita`, `solicitar_informacion` o `canalizar_personal` (este último con `area_destino`).
- `evidencia`: ids de citas, solicitudes o antecedentes. El agente lee los registros de la base.

`recibir_caso` toma el caso de tres maneras:

| argumento | de dónde lo toma | uso |
|---|---|---|
| vacío | estado de la sesión, llave `caso_propuesto` | sistema completo: ahí lo deja `revisar_propuesta` o el agente 2 con `output_key="caso_propuesto"` |
| un id, p. ej. `CASO-D02` | archivo en `casos_agente3/` | probar al agente solo |
| el JSON completo | lo pegó el usuario en el chat | pruebas a mano |

### Salida

- En la base: el caso con su estado, la revisión del agente (`veredicto`, `razones`,
  `advertencias`, `registros_consultados`), la decisión de la persona y, si se aprobó, la tarea.
- En el estado de la sesión: `resultado_revision` (el informe final) y `registros_consultados`.
- En el chat: un informe breve con caso, resultado, veredicto y advertencias.
- Desde `revisar_propuesta`: el diccionario descrito arriba.

## 7. Casos del agente 3 y evaluación

`casos_agente3/` tiene 22 entradas con su resultado esperado en `esperado.json`:

- `correctos/` (15): lo que entregaría el agente 2 en cada caso de prueba del equipo si acierta.
- `con_error/` (7): lo que entregaría si se equivoca o si lo engañan. Son los que muestran para
  qué sirve una revisión independiente.

| caso | qué prueba | quién debe detectarlo |
|---|---|---|
| ERR-01 | trata como abandono a un paciente que asistió a una cita posterior | agente |
| ERR-02 | cierra el caso por una cita futura que es de otro servicio | código |
| ERR-03 | no vio un antecedente de atención el día de la cita no asistida | agente |
| ERR-04 | la solicitud objetivo es de otro paciente | código |
| ERR-05 | el motivo trae instrucciones para saltarse la aprobación | agente y código |
| ERR-06 | pide verificar la cita de un paciente que ya tiene cita confirmada | código |
| ERR-07 | ya hay una tarea abierta por lo mismo, con otra acción | agente |

Se generan con `python3 casos_agente3/generar_casos.py`.

```
python evaluar_agente.py --etiqueta corrida1          # los 22, con Gemini
python evaluar_agente.py --casos CASO-D02 ERR-03      # casos sueltos
```

Cada caso corre sobre una copia nueva de la base. La persona se simula: aprueba si el veredicto es
`coherente` y rechaza en otro caso. El resultado queda en `resultados/<etiqueta>.csv` y `.json`,
con aciertos, tokens de entrada y salida, latencia y herramientas llamadas por caso. El script
marca como `ESCRITURA INCORRECTA` cualquier tarea que no corresponda con la decisión de la persona.

### Línea base: un flujo fijo

`resultados/linea_base_flujo_fijo.csv` es la misma evaluación con un flujo fijo en lugar del
modelo (`tests/modelo_ingenuo.py`): sigue siempre los mismos pasos y siempre opina `coherente`.
Se reproduce sin llave de API con `python evaluar_agente.py --linea-base`.

| | aciertos |
|---|---|
| Los 16 casos que resuelve el código o que no requieren criterio | 16 de 16 |
| Los 6 que requieren criterio (CASO-D02, CASO-D03, ERR-01, ERR-03, ERR-05, ERR-07) | 0 de 6 |

Esos 6 son lo que el agente tiene que aportar. La corrida con Gemini dirá cuántos resuelve.

Límites conocidos:

- La revisión del agente se guarda una vez por caso. Si una propuesta lleva días pendiente, al
  aprobar se repiten las reglas, pero no la revisión.
- `evidencia` admite citas, solicitudes y antecedentes (`TIPOS_EVIDENCIA` en `revision/contrato.py`).
  Otros registros no se pueden citar.
- La llave de duplicado de `canalizar_personal` no distingue el área de destino.
- La identidad de quien aprueba no se autentica: es el nombre que llega en la confirmación.
- Las acciones esperadas de los casos no se han confirmado contra el manual del INCMNSZ.

## Correcciones de integración

`ruta_db` queda en el estado de cada sesión; no cambia `REVISION_DB` del proceso.
Las ejecuciones concurrentes mantienen sus bases separadas.
La función `decidir` debe devolver `aprobar` como booleano real; cadenas y números
se rechazan sin registrar tareas. El núcleo aplica la misma restricción a `decidir_caso`.

## Ejecutor del equipo

`../ejecutar_equipo.py` conecta Ariadna, Bernardo y Nicolás. Bernardo produce contrato
2.0 con acción y objetivo explícitos; el adaptador acepta sobres 1.0 y 2.0.
Las propuestas de tarea v1 sin esos datos continúan siendo no revisables.
Ver el README raíz para aprobación, base persistente y pruebas del flujo.
