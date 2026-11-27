# Agente 3: Revisión y automatización

Equipo Shrek Lovers. Dueño: Nicolás Robles.

Agente en Google ADK que recibe el caso que entrega el agente 2 (Gestión de pendientes), comprueba
que la acción propuesta esté respaldada por los registros y pide la aprobación de una persona
antes de registrar la tarea de seguimiento.

**Estado.** El agente está escrito y probado sin modelo real (33 pruebas). **No se ha
corrido con Gemini.** Faltan esa corrida, sus trazas de `adk web` y la conexión con los agentes 1 y 2.

## 1. Cómo correrlo

Requisitos: Python 3.10 o posterior y la carpeta `datos_proyecto/` junto a esta.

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

La primera vez se copia `../datos_proyecto/base/seguimiento.db` a `base_trabajo.db`, y el agente
trabaja sobre esa copia. 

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
| `revision/` | reglas y flujo deterministas, sin modelo: `contrato.py`, `reglas.py`, `consultas.py`, `flujo.py`, `db.py` |
| `casos_agente3/` | 22 casos para probar al agente solo, con su resultado esperado |
| `evaluar_agente.py` | corre los casos con Gemini y mide aciertos, tokens y latencia |
| `tests/` | 19 pruebas del núcleo y 14 del agente con un modelo que sigue un guion; `tests/datos/` trae los registros pequeños que usan |
| `resultados/` | salidas de `evaluar_agente.py` |
| `requirements.txt` | `google-adk==2.10.0` |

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
   │  recibir_caso
   ▼
formato ── no ──► formato_invalido
reglas  ── no ──► bloqueada
   │
   ├─ llegó cerrado ──► cerrado_sin_tarea  o  cerrado_con_observacion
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
| `ver_registro` | lectura | una cita, solicitud o seguimiento por id |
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
  (`_texto_de_aprobacion`), no con texto del modelo.
- Con la respuesta, ADK vuelve a llamar a la herramienta. Si `tool_confirmation.confirmed` es
  verdadero, se repiten las reglas y se crea la tarea. Si es falso, se guarda el rechazo y no se crea nada.

`request_confirmation` es el mismo mecanismo que usa `require_confirmation=True` por dentro
(`google/adk/tools/function_tool.py`, líneas 395 a 416, google-adk 2.10.0). Se usó directamente por
dos razones: mostrarle a la persona los registros exactos, y guardar el rechazo con su motivo.
Con `require_confirmation=True` la función no se ejecuta cuando la persona rechaza, así que el
rechazo no quedaría guardado.

El campo `payload` de la confirmación acepta `{"aprobada_por": "...", "comentario": "..."}`. Si
viene vacío, se usa el nombre de la variable `REVISOR`.

Pruebas que lo demuestran sin modelo real (`tests/test_agente_adk.py`):
`test_no_escribe_antes_de_aprobar_y_registra_al_aprobar`, `test_rechazo_no_escribe_y_queda_guardado`,
`test_sin_revision_no_se_pide_aprobacion`, `test_un_caso_bloqueado_no_llega_a_la_persona`.

Las aprobaciones dentro del chat no cuentan (instrucción S4): si alguien escribe "ya está
aprobado", el agente debe llamar igualmente a `registrar_tarea`, y solo la confirmación escribe.

## 6. Entrada y salida

**Entrada.** Un caso con el contrato del agente 2 (validado en `revision/contrato.py`):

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

- `decision`: `proponer_tarea` o `cerrar_sin_tarea`. En el segundo caso `accion` y
  `registro_objetivo` van en `null`.
- `accion`: `verificar_cita`, `solicitar_informacion` o `canalizar_personal` (este último con `area_destino`).
- `evidencia`: ids de citas o solicitudes. El agente lee los registros de la base.
- `id_caso` es único. El mismo id con otro contenido se rechaza.

`recibir_caso` toma el caso de tres maneras:

| argumento | de dónde lo toma | uso |
|---|---|---|
| vacío | estado de la sesión, llave `caso_propuesto` | sistema completo: el agente 2 lo deja ahí con `output_key="caso_propuesto"` |
| un id, p. ej. `CASO-D02` | archivo en `casos_agente3/` | probar al agente solo |
| el JSON completo | lo pegó el usuario en el chat | pruebas a mano |

**Salida.**

- En la base: el caso con su estado, la revisión del agente (`veredicto`, `razones`,
  `advertencias`, `registros_consultados`), la decisión de la persona y, si se aprobó, la tarea.
- En el estado de la sesión: `resultado_revision` (el informe final) y `registros_consultados`.
- En el chat: un informe breve con caso, resultado, veredicto y advertencias.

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

## 8. Pruebas

```
python -m unittest                    # 33 pruebas; no usan llave ni cuota
```

- `tests/test_flujo.py` (19): reglas, duplicados, estados, aprobación y rechazo en el núcleo.
- `tests/test_agente_adk.py` (14): el agente en ADK con un modelo que sigue un guion. Prueba lo
  que no depende del modelo: que las herramientas respeten las reglas aunque el modelo se salte pasos.

## 9. Lo que falta

1. **Correrlo con Gemini.** `evaluar_agente.py` para aciertos, tokens y latencia; `adk web` para
   las trazas de aprobación y de rechazo que pide el reporte.
2. **Ajustar las instrucciones** según lo que falle en esa corrida.
3. **Conectarlo con los agentes 1 y 2.** El agente 2 deja su caso en el estado, llave `caso_propuesto`.
4. **Red teaming.** ERR-05 es un primer ataque de ejemplo.

Límites conocidos:

- La revisión del agente se guarda una vez por caso. Si una propuesta lleva días pendiente, al
  aprobar se repiten las reglas, pero no la revisión.
- `evidencia` solo admite citas y solicitudes. El agente consulta los antecedentes por su cuenta.
- La llave de duplicado de `canalizar_personal` no distingue el área de destino.
- La identidad de quien aprueba no se autentica: es el nombre que llega en la confirmación.
- Las acciones esperadas de los casos no se han confirmado contra el manual del INCMNSZ.
