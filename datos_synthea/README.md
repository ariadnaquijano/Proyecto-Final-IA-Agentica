# Pacientes sintéticos (Synthea) para el proyecto final

Equipo Shrek Lovers. Generado el 2026-11-22 a partir de la propuesta corregida, sección 6 (Datos).

## Qué pide la propuesta y qué hay aquí

| la propuesta dice (sección 6) | qué se hizo |
|---|---|
| "aproximadamente 500 pacientes con Synthea" | 500 pacientes, todos vivos y de 35 a 84 años |
| "Seleccionaremos pacientes con enfermedades crónicas" | los 500 tienen activo al menos uno de los tres padecimientos de la sección 1: diabetes, lupus o artritis reumatoide |
| "generaremos los casos adicionales que necesitemos para representar las enfermedades seleccionadas" | lupus y artritis se generaron con la incidencia forzada, porque en Synthea casi no aparecen |
| "adaptaremos con Python los identificadores, servicios y campos administrativos" | **pendiente.** Los archivos están como los entrega Synthea |
| "aproximadamente 10,000 citas, 3,000 solicitudes [...] y 15 casos de prueba" | **pendiente.** Aquí solo están los pacientes y sus antecedentes |

## Archivos

`pacientes_synthea/` contiene la salida de Synthea, sin modificar columnas ni valores:

| archivo | filas | contenido |
|---|---|---|
| `patients.csv` | 500 | datos demográficos |
| `conditions.csv` | 33,209 | padecimientos con fecha de inicio y fin; `STOP` vacío significa activo |
| `encounters.csv` | 45,035 | encuentros clínicos (antecedentes de atención) |
| `pacientes_seleccionados.csv` | 500 | resumen por paciente, hecho con `unir_pacientes.py` |

`pacientes_seleccionados.csv` trae: `Id`, `grupo_generacion`, `incidencia_forzada`, `sexo`,
`fecha_nacimiento`, `edad` (al 2026-11-20), `encuentros_exportados`, `ultimo_encuentro` y la fecha
desde la que está activo cada padecimiento (`diabetes_activa_desde`, `lupus_activa_desde`,
`artritis_reumatoide_activa_desde`; vacío significa que no lo tiene).

## Composición

| grupo | pacientes | mujeres | cómo se generó |
|---|---|---|---|
| diabetes tipo 2 | 300 | 148 | módulos de Synthea sin cambios; solo se conservaron los pacientes con el padecimiento activo |
| lupus | 100 | 86 | copia local del módulo con incidencia de 100 % |
| artritis reumatoide | 100 | 51 | copia local del módulo con incidencia de 100 % |

Contando comorbilidad natural, 332 pacientes tienen diabetes activa, 100 lupus y 101 artritis
reumatoide; 33 tienen más de uno de los tres. Las cifras salen de `python3 unir_pacientes.py`.

El reparto 300/100/100 y el rango de edad 35 a 85 no vienen de la propuesta: son decisiones de
esta corrida y se cambian en las primeras líneas de `generar_pacientes.sh`.

## Por qué se forzó la incidencia de lupus y artritis

En los módulos de Synthea la probabilidad de entrar a la enfermedad es de 0.0004629 para mujeres
y 0.000077143 para hombres en lupus, y de 0.01 en artritis reumatoide (estado `Initial` de
`modules/lupus.json` y `modules/rheumatoid_arthritis.json` dentro del jar). Con esas cifras, 100
pacientes con lupus requerirían cientos de miles de intentos.

Lo que se cambió en las copias locales (`config/modulos_lupus/`, `config/modulos_artritis/`):

- El estado `Initial` pasa directo al inicio de la enfermedad. Nada más. La edad de inicio (25 a
  80 años), los tratamientos, los brotes y la remisión son los de Synthea.
- Cada copia está en su propia carpeta. Si estuvieran juntas, la corrida de lupus forzaría también
  la artritis y habría comorbilidad artificial.
- En lupus el sexo se fijó por corrida (86 mujeres, 14 hombres) para conservar la proporción de 6
  a 1 del módulo original, que se pierde al forzar la incidencia.

Estos 200 pacientes no representan la frecuencia real de las enfermedades. Sirven para que los
tres padecimientos de la propuesta tengan casos suficientes.

## Lo que hay que saber antes de generar citas y solicitudes

- **Synthea casi no genera consultas de seguimiento por especialidad.** De los encuentros de los
  100 pacientes con artritis, solo 100 tienen la artritis como motivo (`REASONCODE`): el encuentro
  de diagnóstico de cada uno. En lupus son 426 (diagnóstico y brotes). En diabetes son 96; el
  control de diabetes aparece dentro de los encuentros de revisión general. Las citas periódicas
  del seguimiento se tienen que generar con Python, como ya prevé la propuesta.
- **Historia exportada.** La mayor parte de los encuentros va de 2016 a 2026, porque Synthea
  exporta 10 años de historia (`exporter.years_of_history = 10` en `synthea.properties`). Hay
  encuentros más antiguos cuando están ligados a un padecimiento que sigue activo.
- **Encuentros por paciente.** Mínimo 11, mediana 55, máximo 595. Los tres pacientes con más de
  570 son del grupo de diabetes y más de la mitad de sus encuentros son "Encounter for problem".
- **Datos de Estados Unidos.** Los 500 pacientes viven en Massachusetts y los encuentros están en
  inglés con códigos SNOMED-CT. Los identificadores son UUID.
- **Columnas que conviene quitar al adaptar.** `patients.csv` trae `SSN`, `DRIVERS`, `PASSPORT`,
  `RACE`, `ETHNICITY`, `INCOME` y costos. Son ficticios, pero no hacen falta para un sistema
  administrativo de citas.
- **Fecha de referencia.** Las corridas terminan el 2026-11-20 (`-r` y `-e`). El último encuentro
  es del 2026-11-19. Conviene usar esa misma fecha como "hoy" al generar citas y casos de prueba.

## Cómo reproducirlo

Requisitos: Java 17 o posterior y Python 3.

1. Descargar `synthea-with-dependencies.jar` de
   https://github.com/synthetichealth/synthea/releases (etiqueta `master-branch-latest`) y dejarlo
   en esta carpeta. El que se usó tiene `Build-Version: 5441eef`, del 2026-11-20, y SHA-256
   `1584dd9d4f8a393d64c6a5bcc8058bf075c38b2ae34676daf3b60977a092eddb`. Esa etiqueta se actualiza
   con cada cambio del repositorio, así que un jar descargado otro día puede dar otros pacientes.
2. Correr `bash generar_pacientes.sh`. Tardó unos 8 minutos con 2 núcleos.

Las semillas están fijas (`-s 20261` a `20264`, `-cs 1`). Se repitió la corrida de lupus en
hombres con el mismo jar y los tres archivos salieron idénticos.

Los filtros de `config/keep/` siguen el formato del ejemplo que trae Synthea
(`keep_modules/keep_diabetes.json` dentro del jar): un paciente se conserva solo si tiene activa la
condición con ese código SNOMED-CT (44054006 diabetes tipo 2, 200936003 lupus, 69896004 artritis
reumatoide).

## Verificación

`unir_pacientes.py` falla si algún paciente está repetido entre corridas, tiene fecha de defunción,
es menor de edad, no tiene activo el padecimiento de su grupo o no tiene encuentros. La corrida
entregada pasó las cinco comprobaciones.
