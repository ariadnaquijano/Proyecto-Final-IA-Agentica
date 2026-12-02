"""Une las corridas de Synthea en un solo conjunto de pacientes y lo verifica.

Entrada:  salida/<grupo>/csv/{patients,conditions,encounters}.csv
Salida:   pacientes_synthea/patients.csv, conditions.csv, encounters.csv   (columnas de Synthea, sin cambios)
          pacientes_synthea/pacientes_seleccionados.csv          (un renglón por paciente, resumen)
"""

import csv
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
FECHA_REFERENCIA = date(2026, 11, 20)
# corrida de Synthea -> grupo de pacientes
CORRIDAS = {"diabetes": "diabetes", "lupus_mujeres": "lupus", "lupus_hombres": "lupus",
            "artritis_reumatoide": "artritis_reumatoide"}
GRUPOS = ["diabetes", "lupus", "artritis_reumatoide"]
INCIDENCIA_FORZADA = {"diabetes": False, "lupus": True, "artritis_reumatoide": True}
CODIGOS = {  # SNOMED-CT, tal como los usan los módulos de Synthea
    "diabetes": "44054006",
    "lupus": "200936003",
    "artritis_reumatoide": "69896004",
}
TABLAS = ["patients", "conditions", "encounters"]


def leer(corrida, tabla):
    with (RAIZ / "salida" / corrida / "csv" / f"{tabla}.csv").open(newline="", encoding="utf-8") as f:
        lector = csv.DictReader(f)
        return lector.fieldnames, list(lector)


def edad(nacimiento: str) -> int:
    n = date.fromisoformat(nacimiento)
    return FECHA_REFERENCIA.year - n.year - ((FECHA_REFERENCIA.month, FECHA_REFERENCIA.day) < (n.month, n.day))


def main():
    datos = {t: [] for t in TABLAS}
    columnas = {}
    grupo_de = {}
    for corrida, grupo in CORRIDAS.items():
        for tabla in TABLAS:
            cols, filas = leer(corrida, tabla)
            if columnas.setdefault(tabla, cols) != cols:
                sys.exit(f"Las columnas de {tabla}.csv cambian entre corridas.")
            datos[tabla] += filas
        for p in leer(corrida, "patients")[1]:
            if p["Id"] in grupo_de:
                sys.exit(f"Paciente repetido entre corridas: {p['Id']}")
            grupo_de[p["Id"]] = grupo

    # Padecimientos activos (sin fecha de fin) por paciente.
    activos = {pid: {} for pid in grupo_de}
    for c in datos["conditions"]:
        for nombre, codigo in CODIGOS.items():
            if c["CODE"] == codigo and not c["STOP"]:
                previo = activos[c["PATIENT"]].get(nombre)
                activos[c["PATIENT"]][nombre] = min(previo, c["START"]) if previo else c["START"]
    encuentros = {pid: 0 for pid in grupo_de}
    ultimo = {pid: "" for pid in grupo_de}
    for e in datos["encounters"]:
        encuentros[e["PATIENT"]] += 1
        ultimo[e["PATIENT"]] = max(ultimo[e["PATIENT"]], e["START"][:10])

    salida = RAIZ / "pacientes_synthea"
    salida.mkdir(exist_ok=True)
    for tabla in TABLAS:
        with (salida / f"{tabla}.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=columnas[tabla])
            w.writeheader()
            w.writerows(datos[tabla])

    resumen, problemas = [], []
    for p in datos["patients"]:
        pid, grupo = p["Id"], grupo_de[p["Id"]]
        fila = {
            "Id": pid,
            "grupo_generacion": grupo,
            "incidencia_forzada": "si" if INCIDENCIA_FORZADA[grupo] else "no",
            "sexo": p["GENDER"],
            "fecha_nacimiento": p["BIRTHDATE"],
            "edad": edad(p["BIRTHDATE"]),
            "encuentros_exportados": encuentros[pid],
            "ultimo_encuentro": ultimo[pid],
        }
        for nombre in CODIGOS:
            fila[f"{nombre}_activa_desde"] = activos[pid].get(nombre, "")
        resumen.append(fila)
        if p["DEATHDATE"]:
            problemas.append(f"{pid}: tiene fecha de defunción")
        if grupo not in activos[pid]:
            problemas.append(f"{pid}: no tiene activo el padecimiento de su grupo ({grupo})")
        if fila["edad"] < 18:
            problemas.append(f"{pid}: menor de edad")
        if encuentros[pid] == 0:
            problemas.append(f"{pid}: sin encuentros exportados")
    with (salida / "pacientes_seleccionados.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(resumen[0]))
        w.writeheader()
        w.writerows(resumen)

    print(f"Pacientes: {len(resumen)}   condiciones: {len(datos['conditions'])}   "
          f"encuentros: {len(datos['encounters'])}")
    for grupo in GRUPOS:
        filas = [r for r in resumen if r["grupo_generacion"] == grupo]
        edades = sorted(r["edad"] for r in filas)
        print(f"  {grupo:<20} {len(filas):>4} pacientes, edad {edades[0]}-{edades[-1]} "
              f"(mediana {edades[len(edades) // 2]}), mujeres {sum(r['sexo'] == 'F' for r in filas)}")
    for nombre in CODIGOS:
        print(f"  con {nombre} activa (cualquier grupo): {sum(bool(r[f'{nombre}_activa_desde']) for r in resumen)}")
    print(f"  con más de uno de los tres padecimientos: "
          f"{sum(sum(bool(r[f'{n}_activa_desde']) for n in CODIGOS) > 1 for r in resumen)}")
    enc = sorted(r["encuentros_exportados"] for r in resumen)
    print(f"  encuentros por paciente: mínimo {enc[0]}, mediana {enc[len(enc) // 2]}, máximo {enc[-1]}")
    if problemas:
        print(f"PROBLEMAS ({len(problemas)}):")
        for x in problemas[:20]:
            print("  -", x)
        sys.exit(1)
    print("Verificación: todos vivos, adultos, con su padecimiento activo y con encuentros.")


if __name__ == "__main__":
    main()
