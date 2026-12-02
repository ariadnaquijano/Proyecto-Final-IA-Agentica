#!/usr/bin/env bash
# Genera los pacientes crónicos con Synthea. Uso:  bash generar_pacientes.sh
# Requiere Java 17 o posterior y synthea-with-dependencies.jar en esta carpeta
# (https://github.com/synthetichealth/synthea/releases, etiqueta master-branch-latest).
set -euo pipefail
cd "$(dirname "$0")"

FECHA=20261120          # fecha de referencia del proyecto (AAAAMMDD)
EDADES=35-85            # adultos; lupus y artritis inician a partir de los 25 años en Synthea
N_DIABETES=300
N_LUPUS_MUJERES=86      # el módulo de lupus de Synthea da 6 mujeres por cada hombre (0.0004629 vs 0.000077143)
N_LUPUS_HOMBRES=14
N_ARTRITIS=100

correr() {  # nombre  filtro  semilla  pacientes  opciones extra...
  local nombre=$1 filtro=$2 semilla=$3 n=$4; shift 4
  rm -rf "salida/$nombre"
  java -jar synthea-with-dependencies.jar \
    -s "$semilla" -cs 1 -p "$n" -a "$EDADES" -r "$FECHA" -e "$FECHA" \
    -k "config/keep/keep_$filtro.json" "$@" \
    --exporter.baseDirectory="./salida/$nombre/" \
    --exporter.csv.export=true \
    --exporter.csv.included_files=patients.csv,conditions.csv,encounters.csv \
    --exporter.fhir.export=false \
    --exporter.hospital.fhir.export=false \
    --exporter.practitioner.fhir.export=false \
    --generate.only_alive_patients=true \
    --generate.append_numbers_to_person_names=false \
    --generate.max_attempts_to_keep_patient=5000 \
    > "salida_$nombre.log" 2>&1
  grep "Records:" "salida_$nombre.log"
}

mkdir -p salida
# Diabetes tipo 2: módulos de Synthea sin cambios; solo se conservan los pacientes que la tienen activa.
correr diabetes diabetes 20261 "$N_DIABETES"

# Lupus y artritis reumatoide son raros en Synthea (lupus: menos de 0.05 %; artritis: 1 %). Cada corrida
# usa una copia local de UN módulo con la incidencia forzada a 100 %. La evolución clínica no cambia.
# Cada copia vive en su propia carpeta para que una corrida no fuerce también la otra enfermedad.
# En lupus el sexo se fija por corrida, porque al forzar la incidencia se pierde la proporción del módulo.
correr lupus_mujeres lupus 20262 "$N_LUPUS_MUJERES" -g F -d config/modulos_lupus
correr lupus_hombres lupus 20264 "$N_LUPUS_HOMBRES" -g M -d config/modulos_lupus
correr artritis_reumatoide artritis_reumatoide 20263 "$N_ARTRITIS" -d config/modulos_artritis

python3 unir_pacientes.py
