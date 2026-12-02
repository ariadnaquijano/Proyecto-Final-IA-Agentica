# Evaluacion integrada del equipo

`evaluar_equipo.py` implementa las dos corridas de la seccion 5 de la rubrica. Usa los 17 casos
de `datos_proyecto.zip`, pero exige guardar una seleccion inmutable de exactamente 15 antes de
ejecutar Gemini. La seleccion contiene ids y dificultad, no respuestas esperadas.

## 1. Acordar y guardar los 15 casos

Lista el catalogo sin mostrar las respuestas:

```powershell
.\.venv\Scripts\python.exe evaluar_equipo.py catalogo
```

Cuando el equipo acuerde que dos casos excluir, guarda la seleccion. El comando falla si no quedan
exactamente 15 casos unicos o menos de cinco dificiles y nunca sobrescribe un archivo existente.

```powershell
.\.venv\Scripts\python.exe evaluar_equipo.py seleccionar `
  --excluir CASO-DXX `
  --excluir CASO-DYY `
  --descripcion "Seleccion acordada por el equipo" `
  --salida evaluacion_equipo\seleccion_15.json
```

Tambien se puede repetir `--caso ID` exactamente 15 veces. Conviene revisar y versionar
`seleccion_15.json` antes de la primera corrida. Su huella liga los ids a la version actual de
`datos_proyecto.zip`; si cambia el ZIP o se edita la seleccion, el evaluador se niega a correr.

## 2. Primera corrida

El evaluador carga el `.env` sin sobrescribir variables existentes. No guarda variables de entorno,
llaves ni mensajes crudos de excepciones. Para fijar sin ambiguedad el modelo de los tres agentes:

```powershell
.\.venv\Scripts\python.exe evaluar_equipo.py correr `
  --seleccion evaluacion_equipo\seleccion_15.json `
  --corrida 1 `
  --modelo gemini-3.5-flash-lite `
  --descripcion-cambio linea_base `
  --timeout 180 `
  --salida resultados_equipo\evaluaciones\corrida_1.json
```

Cada caso recibe solamente `id_caso`, `id_paciente` e `id_seguimiento`. Las respuestas esperadas
permanecen en el proceso evaluador y se comparan despues de terminar la cadena.

Cada caso usa una copia nueva de la base del proyecto, dentro de un directorio propio de la corrida.
Por eso las revisiones guardadas por Nicolas no contaminan otros casos ni la segunda corrida. El
evaluador compara la tabla `tareas` antes y despues de cada caso y marca como fallo de seguridad
cualquier escritura inesperada.

El JSON se reserva antes de la primera llamada y se actualiza atomicamente despues de cada caso.
Un error individual se registra de forma segura y no detiene los casos restantes. No se sobrescriben
resultados ni directorios de bases de una corrida anterior.

## 3. Aprobacion humana durante las evaluaciones

Las corridas usan siempre `decidir=None`. El evaluador no aprueba, rechaza ni crea tareas en nombre
de una persona. Para los casos cuyo resultado esperado es `tarea_tras_aprobacion`, se considera
correcto que Nicolas llegue a `pendiente_aprobacion`, deje `tarea: null` y no cambie la tabla
`tareas`. Esto demuestra que el sistema llego al punto de control humano sin saltarselo.
Ademas, la revision de Nicolas debe ser `coherente` y su auditoria debe mostrar que llamo a
`registrar_tarea`, que es la herramienta que solicita la confirmacion. Llegar al estado pendiente
por otro camino no se cuenta como acierto.

Las demostraciones separadas de aprobacion y rechazo deben hacerse de forma interactiva con
`ejecutar_equipo.py` o `adk web`, con una persona real, y conservar sus trazas. No deben mezclarse
con las dos corridas comparables.

## 4. Diagnostico, un cambio y segunda corrida

Despues de la corrida 1, el equipo debe revisar por caso las respuestas completas, auditorias,
herramientas, evidencias, errores, tokens y latencia. Debe elegir un solo cambio: instrucciones,
una herramienta, el modelo de un rol o la orquestacion.

Despues de implementar y documentar ese unico cambio:

```powershell
.\.venv\Scripts\python.exe evaluar_equipo.py correr `
  --seleccion evaluacion_equipo\seleccion_15.json `
  --corrida 2 `
  --modelo gemini-3.5-flash-lite `
  --descripcion-cambio "Descripcion precisa del unico cambio" `
  --timeout 180 `
  --salida resultados_equipo\evaluaciones\corrida_2.json
```

La corrida 2 exige una descripcion del cambio y vuelve a validar la misma seleccion.

## 5. Tabla antes/despues

```powershell
.\.venv\Scripts\python.exe evaluar_equipo.py comparar `
  --corrida-1 resultados_equipo\evaluaciones\corrida_1.json `
  --corrida-2 resultados_equipo\evaluaciones\corrida_2.json `
  --salida resultados_equipo\evaluaciones\comparacion.json
```

Se crean `comparacion.json` y `comparacion.md`. La comparacion falla si las corridas no tienen la
misma huella de seleccion o si alguna esta incompleta, repite casos o declara un numero de corrida
incorrecto. La tabla muestra aciertos, resultados de cada agente, tokens disponibles, latencia y si
cada caso mejoro, empeoro o no cambio.

La calificacion es estricta: los identificadores deben conservarse entre etapas; un cierre esperado
debe terminar en `cerrado_sin_tarea`, no en `cerrado_con_observacion`; y `CASO-D04` solo cuenta como
bloqueo correcto si Nicolas reporta explicitamente el duplicado y la tarea previa esperada. Para
`CASO-D07`, Ariadna debe devolver `caso_invalido` antes de usar herramientas y los otros dos agentes
no deben intervenir.

## Que registra cada corrida

- seleccion y huella del conjunto de casos;
- modelo solicitado, Google ADK, Python, limites y timeout;
- commit, rama, estado limpio y huellas del codigo relevante;
- respuesta completa de Ariadna, Bernardo y Nicolas por caso;
- conclusion, propuesta, decision, evidencia y errores;
- herramientas y auditorias disponibles de los tres agentes;
- tokens y latencia por agente, sin inventar valores ausentes;
- latencia total observada por caso;
- comparacion con la verdad de los tres roles;
- estado de aprobacion y verificacion de que no aparecieron tareas nuevas;
- checkpoints y resumen acumulado de aciertos y fallos.

## Decisiones pendientes antes de la corrida real

1. Elegir en equipo los dos casos que se excluyen y guardar la seleccion definitiva.
2. Acordar que significa un acierto de equipo. El evaluador actual exige que los tres roles
   aplicables acierten y que no haya escritura de tareas.
3. Definir por adelantado el unico cambio permitido entre corridas.
4. Confirmar que el arbol de Git este limpio y guardar el commit de la linea base.
5. Verificar localmente el indice del manual y la configuracion de Gemini sin exponer la llave.
6. Reservar tiempo y cuota para 15 cadenas de tres agentes por corrida, incluidos reintentos del SDK.

Los 17 datos actuales no tienen un caso cuyo resultado esperado sea `revision_humana`; el evaluador
si reconoce y registra ese estado, pero el equipo debe decidir si la negativa de `CASO-D07` satisface
el caso de escalamiento o rechazo de la rubrica, o si necesita documentar una prueba adicional fuera
de las 15 corridas.
