# Resultados de pruebas del Agente 1

Fecha de ejecucion: 28 de noviembre de 2026. Entorno: Windows, Python 3.10.0 y
`google-adk==1.39.1`.

## Modulo de Ariadna

Comando:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s agente_seguimiento\tests -v
```

Resultado final: **12 pruebas ejecutadas, 12 aprobadas**.

Cobertura observada:

- cinco recorridos del Runner ADK con modelos simulados: reprogramacion confirmada, solicitud
  pendiente, inasistencia sin evidencia posterior, otra especialidad y registros contradictorios;
- rechazo de evidencia no consultada perteneciente a otro paciente;
- normalizacion de un antecedente con instruccion maliciosa;
- SQLite de solo lectura;
- contrato JSON de Bernardo;
- adaptador Ariadna -> `procesar_reporte` con ambos modelos simulados.

La primera corrida tuvo 10 aprobadas y 1 fallida: la prueba esperaba que `CIT-09572` tuviera fecha
`2026-10-31`, pero el registro real indica `2026-11-02`. Se corrigio solo la asercion. La segunda y
la tercera corrida terminaron sin fallos.

Comprobaciones adicionales:

```text
python -m compileall: aprobado
python -m pip check: No broken requirements found
git diff --check: aprobado
adk --version: 1.39.1
```

Una entrada vacia por la CLI devolvio `estado: error_entrada` sin intentar usar Gemini.

## Modulo existente de Bernardo

Se ejecuto su suite sin modificarla:

```powershell
cd bernardo
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Resultado: **102 pruebas, 99 aprobadas y 3 fallidas**.

1. `test_cli_valida_archivos_entregados_sin_dependencias`: el contenido de
   `pacientes.json` difiere del hash del manifiesto en este checkout de Windows.
2. `test_tiempo_limite`: devolvio `error_ejecucion` en vez de `tiempo_agotado` con ADK 1.39.1.
3. `test_ejemplos_desde_otra_carpeta_sin_dependencias`: la consola CP1252 no pudo codificar el
   caracter Unicode U+2192.

La prueba propia de integracion de Ariadna a la funcion real de Bernardo si aprobo. Estos tres
fallos se conservan como diagnostico; no se modifico el codigo de Bernardo.

## Modulo existente de Nicolas

Se ejecuto el nucleo determinista, que no depende de ADK 2.10:

```powershell
cd "Agente 3 - Nicolas"
..\.venv\Scripts\python.exe -m unittest tests.test_flujo -v
```

Resultado: **19 pruebas, 19 aprobadas**. No se ejecuto `test_agente_adk.py` porque el entorno de
Ariadna fija ADK 1.39.1 y Nicolas declara ADK 2.10.0.

## Integracion real Ariadna -> Bernardo

El 30 de noviembre de 2026 se ejecuto el caso sintetico `CASO-C04` en secuencia con los agentes de
Ariadna y Bernardo. El resultado completo se conservo en
`resultados/integracion_c04_real_20261130_01.json`.

El modelo registrado por la auditoria de Ariadna fue `gemini-3.5-flash-lite`. Ariadna termino con
`estado: ok`, `validacion_salida: aceptada` y la conclusion `reprogramacion`. Consulto las
herramientas `consultar_contexto`, `consultar_citas` y `consultar_solicitudes`; sustento el reporte
con una cita cancelada, la solicitud de reprogramacion atendida y la cita posterior confirmada.

Bernardo termino con `estado: ok`, `validacion_salida: aceptada` y la decision
`cerrar_sin_pendiente`. Realizo una consulta a su manual mediante `buscar_procedimiento`, recupero
las referencias `P3-A3` y `P3-A4`, y fundamento su decision con los mismos tres identificadores de
evidencia entregados por Ariadna. No propuso ni registro una tarea.

Se validaron localmente el reporte de Ariadna contra
`bernardo/contratos/v1/reporte.schema.json` y el sobre de Bernardo contra
`bernardo/contratos/v1/resultado.schema.json`. Tambien se comprobo que los identificadores de caso,
paciente y seguimiento coinciden entre agentes, que la evidencia citada por Bernardo pertenece al
reporte de Ariadna y que todas sus referencias fueron recuperadas durante la ejecucion.

La auditoria de Ariadna registro **7,414 tokens de entrada**, **255 tokens de salida** y
**3,850 ms de latencia**. El sobre de Bernardo no registra el modelo efectivo, tokens ni latencia,
por lo que no se atribuyen ni estiman esas metricas para el segundo agente o para la secuencia
completa.

Esta prueba demuestra una ejecucion real exitosa del enlace Ariadna -> Bernardo para un solo caso
de reprogramacion. No demuestra el comportamiento de la integracion en casos ambiguos, errores del
proveedor, limites de llamadas o tiempos agotados; tampoco sustituye las dos corridas de los 15
casos ni prueba la frontera Bernardo -> Nicolas.

## Pendiente

- Solo la integracion `CASO-C04` descrita arriba uso Gemini real; las demas pruebas fueron locales o
  utilizaron modelos simulados.
- Hay tokens y latencia reales de Ariadna para `CASO-C04`, pero no de Bernardo ni de la secuencia
  completa; tampoco se ha calculado un costo verificable.
- Faltan las dos corridas de los 15 casos y las trazas de ADK Web.
- Falta resolver el contrato Bernardo -> Nicolas y el conflicto de version de ADK.

## Actualizacion del 1 de diciembre de 2026

- El conflicto de version quedo resuelto: los tres agentes fijan `google-adk==1.39.1` en su
  `requirements.txt`, y las pruebas del agente 3 que usan ADK ya corren en el mismo entorno.
- El contrato Bernardo -> Nicolas es el v2 (`bernardo/contratos/v2/`), que usa `flujo_equipo.py`.
- Pruebas del Agente 1: 28 ejecutadas, 28 aprobadas, con Python 3.12.16 y con Python 3.10.12.
  Siguen sin usar Gemini.
- Siguen pendientes las corridas de los casos con Gemini y las trazas de ADK Web.
