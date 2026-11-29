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

## Pendiente

- Ninguna prueba descrita aqui uso Gemini real.
- No hay tokens, costo ni latencia de proveedor validos.
- Faltan las dos corridas de los 15 casos y las trazas de ADK Web.
- Falta resolver el contrato Bernardo -> Nicolas y el conflicto de version de ADK.
