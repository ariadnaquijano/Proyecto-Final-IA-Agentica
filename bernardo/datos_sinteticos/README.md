# Datos sintéticos para el proyecto de IA Agéntica

Conjunto administrativo ficticio: **500 pacientes, 10,000 citas y 3,000 solicitudes**.
Incluye **1,000 seguimientos** para resolver las relaciones entre los registros.
Formato: listas de objetos JSON, codificación UTF-8, fechas `AAAA-MM-DD` y ausencias
expresadas con `null`. El manifiesto es un objeto JSON.

## Procedencia y alcance

Los datos se crearon con `generar_datos.py`, usando exclusivamente la biblioteca
estándar de Python, semilla `20261123` y fecha de corte `2026-11-23`. No contienen
expedientes, nombres ni contactos de personas reales. Los nombres son etiquetas
como `Paciente sintético 0001`.

**No son una exportación de Synthea.** La propuesta del equipo menciona Synthea,
pero no estaba instalado y la red del entorno impedía descargarlo. Este conjunto
permite desarrollar y probar la lógica administrativa; no satisface por sí solo
el compromiso de usar Synthea si ese requisito se mantiene para la entrega.

Es un conjunto diseñado para pruebas, sin pretensión de representar prevalencias,
frecuencias clínicas, carga hospitalaria real ni intervalos de atención recomendados.
Cada paciente tiene dos condiciones simuladas: diabetes tipo 2 y una de lupus o
artritis reumatoide. Estas asignaciones y las especialidades son convenciones de la
simulación. No se infieren diagnósticos a partir de los datos.

## Archivos y campos

### `pacientes.json` — 500 filas

| Campo | Significado |
|---|---|
| `id_paciente` | Clave única `PAC-SIM-0001` a `PAC-SIM-0500`. |
| `nombre` | Etiqueta ficticia, no un nombre real. |
| `fecha_nacimiento` | Fecha inventada; personas adultas al inicio de los registros. |
| `condiciones_simuladas` | Dos etiquetas utilizadas para construir los seguimientos. |
| `es_sintetico` | Siempre `true`. |

### `seguimientos.json` — 1,000 filas

| Campo | Significado |
|---|---|
| `id_seguimiento` | Clave única `SEG-SIM-0001` a `SEG-SIM-1000`. |
| `id_paciente` | Referencia a `pacientes.json`. |
| `condicion_simulada` | Una de las condiciones del paciente. |
| `especialidad` | `endocrinologia` o `reumatologia`. |
| `fecha_inicio` | Inicio administrativo del seguimiento. |

Cada paciente tiene dos seguimientos. Una atención en uno no prueba que se haya
resuelto el pendiente del otro. La tabla no declara cierres clínicos.

### `citas.json` — 10,000 filas

| Campo | Significado |
|---|---|
| `id_cita` | Clave única `CITA-SIM-00001` a `CITA-SIM-10000`. |
| `id_paciente`, `id_seguimiento` | Referencias al paciente y al seguimiento de esa cita. |
| `especialidad` | Coincide con la del seguimiento. |
| `fecha_cita` | Día previsto de la consulta. |
| `fecha_registro` | Día en que se registró la cita. |
| `fecha_estado` | Día en que se registró su estado actual. |
| `estado` | `atendida`, `no_asistio`, `cancelada` o `programada`. |
| `id_cita_anterior` | Cita que se reprogramó, o `null` si no existe vínculo confirmado. |

Todas las citas `programada` son futuras respecto de la fecha de corte; las
atenciones e inasistencias ya ocurrieron. Las cancelaciones se registran antes de
la fecha prevista. Se usan fechas sin hora; no se modela disponibilidad de médicos
ni consultorios. Los identificadores no deben usarse para ordenar cronológicamente.

### `solicitudes.json` — 3,000 filas

| Campo | Significado |
|---|---|
| `id_solicitud` | Clave única `SOL-SIM-0001` a `SOL-SIM-3000`. |
| `id_paciente`, `id_seguimiento` | Paciente y seguimiento al que corresponde la petición. |
| `tipo` | `reprogramacion` en este conjunto. |
| `estado` | Estado administrativo definido abajo. |
| `fecha_solicitud` | Día posterior a la inasistencia o cancelación que la motiva. |
| `fecha_resolucion` | Día de asignación, atención o cancelación; `null` para solicitudes abiertas. |
| `id_cita_origen` | Referencia a la cita que motivó la solicitud. |
| `id_cita_destino` | Referencia a la nueva cita, o `null` mientras no exista asignación. |
| `motivo` | Descripción ficticia del motivo administrativo. |

Estados:

- `pendiente`: resultado sin resolver; no hay cita destino ni fecha de resolución.
- `en_espera`: registrada en espera; no hay cita destino ni fecha de resolución.
- `cita_asignada`: hay cita futura confirmada; la resolución corresponde a su asignación.
- `resuelta`: la cita destino fue atendida; la resolución corresponde a esa atención.
- `cancelada`: la cita destino fue cancelada; se conserva su vínculo para rastrear el historial.

`fecha_resolucion` no significa cierre clínico. Una solicitud cancelada no demuestra
que el seguimiento esté resuelto.

### `manifiesto.json`

Registra procedencia, semilla, fecha de corte, cantidades, distribución de estados,
escenarios y hashes SHA-256 de los cuatro archivos de datos. No contiene una
evaluación de decisiones del modelo ni reemplaza los casos de aceptación del equipo.

## Reglas de generación

Cada paciente aporta 20 citas y 6 solicitudes. Se construyen dos historiales con
10 citas y 3 solicitudes cada uno. Cada historial incluye dos reprogramaciones
antiguas atendidas y una situación administrativa reciente. Los seis escenarios se
alternan entre los 1,000 historiales:

1. Inasistencia con nueva cita futura confirmada.
2. Inasistencia con solicitud pendiente.
3. Inasistencia con solicitud en lista de espera.
4. Inasistencia con atención posterior en el mismo seguimiento.
5. Inasistencia con reprogramación posteriormente cancelada.
6. Inasistencia con solicitud pendiente y atención posterior en otra especialidad,
   perteneciente al otro seguimiento del paciente y sin vínculo de reprogramación.

En el sexto escenario, la atención se asigna al otro seguimiento; por eso no todos
los seguimientos tienen exactamente diez citas, aunque cada paciente sí tiene veinte.
No se introducen claves rotas para representar dudas: la dificultad está en interpretar
las relaciones y estados existentes. No hay datos de tareas ni aprobaciones humanas.

Los prefijos `PAC-SIM-`, `SEG-SIM-`, `CITA-SIM-` y `SOL-SIM-` separan este conjunto
de los tres ejemplos existentes. No se deben unir ambos conjuntos suponiendo que
`P-001` y `PAC-SIM-0001` representan al mismo paciente.

## Uso con los agentes

Ariadna puede consultar estas tablas por paciente y seguimiento, ordenar por fecha y
seguir los vínculos entre solicitudes y citas. Para producir el contrato existente,
debe copiar los identificadores del paciente y seguimiento y usar el `id_cita` o
`id_solicitud` como `id` de cada evidencia, con un `detalle` derivado del registro.
El `id_caso` se asigna al construir un caso de evaluación; estas tablas no incluyen
reportes de Ariadna ni decisiones esperadas de Bernardo.

La mera coincidencia de paciente o una atención en otra especialidad no establece
un vínculo con la solicitud. Nicolás deberá agregar su propia tabla de tareas para
comprobar duplicados, pedir aprobación humana y registrar las acciones autorizadas.

## Validar y reproducir

Desde la raíz del proyecto:

```bash
.venv/bin/python generar_datos.py --validar
.venv/bin/python -m unittest discover -v
```

Para producir una copia idéntica, usa un destino nuevo:

```bash
.venv/bin/python generar_datos.py --salida datos_sinteticos_copia
```

Puedes variar `--semilla` y `--fecha-corte AAAA-MM-DD`. El generador conserva las
cantidades y se niega a sobrescribir archivos de datos existentes. La validación
comprueba cantidades, claves únicas, referencias, correspondencia de pacientes,
especialidades, estados, cronología y hashes del manifiesto.
