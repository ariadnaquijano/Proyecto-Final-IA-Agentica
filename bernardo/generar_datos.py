"""Genera y valida datos administrativos ficticios, reproducibles y sin dependencias."""

import argparse
from collections import Counter
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import random

SEMILLA = 20261123
FECHA_CORTE = date(2026, 11, 23)
CANTIDADES = {"pacientes": 500, "seguimientos": 1000, "citas": 10000, "solicitudes": 3000}
CONDICIONES = (
    ("diabetes_tipo_2", "endocrinologia"),
    ("lupus", "reumatologia"),
    ("artritis_reumatoide", "reumatologia"),
)
ESCENARIOS = (
    "reprogramacion_confirmada", "solicitud_pendiente", "lista_de_espera",
    "atencion_posterior_mismo_seguimiento", "reprogramacion_cancelada",
    "atencion_en_otra_especialidad_sin_vinculo",
)


def generar(semilla=SEMILLA, fecha_corte=FECHA_CORTE):
    """Cada paciente tiene dos seguimientos, veinte citas y seis solicitudes."""
    rng = random.Random(semilla)
    datos = {nombre: [] for nombre in CANTIDADES}
    if fecha_corte.year < 2000:
        raise ValueError("La fecha de corte debe ser del año 2000 o posterior")

    for numero in range(1, 501):
        id_paciente = f"PAC-SIM-{numero:04d}"
        # Asignación de perfiles para pruebas; no representa prevalencia clínica.
        condiciones = [CONDICIONES[0], rng.choice(CONDICIONES[1:])]
        datos["pacientes"].append({
            "id_paciente": id_paciente,
            "nombre": f"Paciente sintético {numero:04d}",
            "fecha_nacimiento": (fecha_corte - timedelta(days=rng.randint(20 * 366, 90 * 365))).isoformat(),
            "condiciones_simuladas": [c[0] for c in condiciones],
            "es_sintetico": True,
        })
        for posicion, (condicion, especialidad) in enumerate(condiciones):
            indice = (numero - 1) * 2 + posicion + 1
            datos["seguimientos"].append({
                "id_seguimiento": f"SEG-SIM-{indice:04d}",
                "id_paciente": id_paciente,
                "condicion_simulada": condicion,
                "especialidad": especialidad,
                "fecha_inicio": (fecha_corte - timedelta(days=720)).isoformat(),
            })

    for indice, seguimiento in enumerate(datos["seguimientos"]):
        escenario = indice % len(ESCENARIOS)
        desfase = rng.randint(0, 6)
        dias = [-650, -580, -510, -480, -390, -320, -290, -200, -70, -35]
        estados = ["atendida", "atendida", "no_asistio", "atendida", "atendida",
                   "cancelada", "atendida", "atendida", "no_asistio", "atendida"]
        if escenario == 0:
            dias[9] = rng.randint(14, 60)
            estados[9] = "programada"
        elif escenario in (1, 2):
            estados[8], estados[9] = "atendida", "no_asistio"
        elif escenario == 4:
            estados[9] = "cancelada"

        citas = []
        for posicion, (dia, estado) in enumerate(zip(dias, estados)):
            fecha = fecha_corte + timedelta(days=dia - desfase)
            fecha_registro = fecha - timedelta(days=30)
            fecha_estado = fecha - timedelta(days=10) if estado == "cancelada" else fecha
            if estado == "programada":
                fecha_registro = fecha_corte - timedelta(days=67 + desfase)
                fecha_estado = fecha_registro
            pertenencia = seguimiento
            if escenario == 5 and posicion == 9:
                # Hay atención del mismo paciente, pero pertenece al otro seguimiento.
                pertenencia = datos["seguimientos"][indice ^ 1]
            cita = {
                "id_cita": f"CITA-SIM-{len(datos['citas']) + 1:05d}",
                "id_paciente": seguimiento["id_paciente"],
                "id_seguimiento": pertenencia["id_seguimiento"],
                "especialidad": pertenencia["especialidad"],
                "fecha_cita": fecha.isoformat(),
                "fecha_registro": fecha_registro.isoformat(),
                "fecha_estado": fecha_estado.isoformat(),
                "estado": estado,
                "id_cita_anterior": None,
            }
            citas.append(cita)
            datos["citas"].append(cita)

        pares = [(2, 3, "resuelta"), (5, 6, "resuelta")]
        pares.append({
            0: (8, 9, "cita_asignada"),
            1: (9, None, "pendiente"),
            2: (9, None, "en_espera"),
            3: (8, 9, "resuelta"),
            4: (8, 9, "cancelada"),
            5: (8, None, "pendiente"),
        }[escenario])
        for posicion_origen, posicion_destino, estado in pares:
            origen = citas[posicion_origen]
            destino = citas[posicion_destino] if posicion_destino is not None else None
            fecha_solicitud = date.fromisoformat(origen["fecha_estado"]) + timedelta(days=1)
            fecha_resolucion = None
            if destino:
                destino["id_cita_anterior"] = origen["id_cita"]
                destino["fecha_registro"] = (fecha_solicitud + timedelta(days=2)).isoformat()
                if estado == "cita_asignada":
                    destino["fecha_estado"] = destino["fecha_registro"]
                fecha_resolucion = destino["fecha_estado"]
            datos["solicitudes"].append({
                "id_solicitud": f"SOL-SIM-{len(datos['solicitudes']) + 1:04d}",
                "id_paciente": seguimiento["id_paciente"],
                "id_seguimiento": seguimiento["id_seguimiento"],
                "tipo": "reprogramacion",
                "estado": estado,
                "fecha_solicitud": fecha_solicitud.isoformat(),
                "fecha_resolucion": fecha_resolucion,
                "id_cita_origen": origen["id_cita"],
                "id_cita_destino": destino["id_cita"] if destino else None,
                "motivo": "Cambio administrativo tras inasistencia o cancelación; registro ficticio.",
            })
    validar_datos(datos, fecha_corte)
    return datos


def validar_datos(datos, fecha_corte=FECHA_CORTE):
    """Comprueba cantidades, claves, pertenencia, estados y cronología."""
    def exigir(condicion, mensaje):
        if not condicion:
            raise ValueError(mensaje)

    indices = {}
    for tabla, clave in (("pacientes", "id_paciente"), ("seguimientos", "id_seguimiento"),
                         ("citas", "id_cita"), ("solicitudes", "id_solicitud")):
        exigir(len(datos[tabla]) == CANTIDADES[tabla], f"Cantidad incorrecta de {tabla}")
        identificadores = [fila[clave] for fila in datos[tabla]]
        exigir(all(isinstance(i, str) and i.strip() for i in identificadores), f"IDs inválidos en {tabla}")
        exigir(len(set(identificadores)) == len(identificadores), f"IDs duplicados en {tabla}")
        indices[tabla] = {fila[clave]: fila for fila in datos[tabla]}

    for paciente in datos["pacientes"]:
        exigir(paciente["es_sintetico"] is True, "Paciente sin marca sintética")
        exigir(date.fromisoformat(paciente["fecha_nacimiento"]) < fecha_corte, "Nacimiento futuro")

    for seguimiento in datos["seguimientos"]:
        exigir(seguimiento["id_paciente"] in indices["pacientes"], "Paciente de seguimiento inexistente")
        paciente = indices["pacientes"][seguimiento["id_paciente"]]
        exigir(seguimiento["condicion_simulada"] in paciente["condiciones_simuladas"], "Condición inconsistente")
        exigir(paciente["fecha_nacimiento"] < seguimiento["fecha_inicio"] <= fecha_corte.isoformat(), "Inicio inválido")

    for tabla in ("citas", "solicitudes"):
        for fila in datos[tabla]:
            exigir(fila["id_seguimiento"] in indices["seguimientos"], "Seguimiento inexistente")
            seguimiento = indices["seguimientos"][fila["id_seguimiento"]]
            exigir(fila["id_paciente"] == seguimiento["id_paciente"], "Paciente y seguimiento no corresponden")

    for cita in datos["citas"]:
        seguimiento = indices["seguimientos"][cita["id_seguimiento"]]
        exigir(cita["especialidad"] == seguimiento["especialidad"], "Especialidad inconsistente")
        fecha, registro, cambio = (date.fromisoformat(cita[c]) for c in ("fecha_cita", "fecha_registro", "fecha_estado"))
        exigir(date.fromisoformat(seguimiento["fecha_inicio"]) <= registro <= cambio <= fecha_corte, "Cronología de cita inválida")
        exigir(registro <= fecha, "Registro posterior a la cita")
        exigir(cita["estado"] in {"atendida", "no_asistio", "programada", "cancelada"}, "Estado de cita desconocido")
        if cita["estado"] in {"atendida", "no_asistio"}:
            exigir(fecha == cambio <= fecha_corte, "Atención o inasistencia futura")
        elif cita["estado"] == "programada":
            exigir(fecha > fecha_corte and cambio == registro, "Cita programada vencida o inconsistente")
        else:
            exigir(cambio <= fecha, "Cancelación posterior a la cita")
        if cita["id_cita_anterior"] is not None:
            exigir(cita["id_cita_anterior"] in indices["citas"], "Cita anterior inexistente")
            anterior = indices["citas"][cita["id_cita_anterior"]]
            exigir(anterior["id_seguimiento"] == cita["id_seguimiento"], "Reprogramación de otro seguimiento")
            exigir(anterior["fecha_cita"] < cita["fecha_cita"], "Reprogramación no posterior")

    destinos = set()
    for solicitud in datos["solicitudes"]:
        exigir(solicitud["tipo"] == "reprogramacion", "Tipo de solicitud desconocido")
        exigir(solicitud["estado"] in {"resuelta", "cita_asignada", "pendiente", "en_espera", "cancelada"}, "Estado de solicitud desconocido")
        exigir(solicitud["id_cita_origen"] in indices["citas"], "Cita origen inexistente")
        origen = indices["citas"][solicitud["id_cita_origen"]]
        exigir(origen["id_seguimiento"] == solicitud["id_seguimiento"], "Solicitud de otro seguimiento")
        fecha = date.fromisoformat(solicitud["fecha_solicitud"])
        exigir(date.fromisoformat(origen["fecha_estado"]) <= fecha <= fecha_corte, "Fecha de solicitud inconsistente")
        exigir(origen["estado"] in {"no_asistio", "cancelada"}, "Origen sin inasistencia ni cancelación")
        destino_id = solicitud["id_cita_destino"]
        if solicitud["estado"] in {"pendiente", "en_espera"}:
            exigir(destino_id is None and solicitud["fecha_resolucion"] is None, "Solicitud abierta con resolución")
            continue
        exigir(destino_id in indices["citas"], "Destino inexistente")
        exigir(destino_id not in destinos, "Destino asignado a varias solicitudes")
        destinos.add(destino_id)
        destino = indices["citas"][destino_id]
        exigir(destino["id_cita_anterior"] == origen["id_cita"], "Vínculo de reprogramación inconsistente")
        exigir(destino["id_seguimiento"] == solicitud["id_seguimiento"], "Destino de otro seguimiento")
        exigir(fecha <= date.fromisoformat(destino["fecha_registro"]) <= date.fromisoformat(solicitud["fecha_resolucion"]) <= fecha_corte, "Resolución inconsistente")
        esperado = {"resuelta": "atendida", "cita_asignada": "programada", "cancelada": "cancelada"}[solicitud["estado"]]
        exigir(destino["estado"] == esperado, "Solicitud y cita destino tienen estados incompatibles")


def guardar(datos, carpeta, semilla=SEMILLA, fecha_corte=FECHA_CORTE):
    """Escribe exclusivamente en una carpeta sin archivos de datos previos."""
    validar_datos(datos, fecha_corte)
    carpeta = Path(carpeta)
    rutas = [carpeta / f"{tabla}.json" for tabla in (*CANTIDADES, "manifiesto")]
    if any(ruta.exists() for ruta in rutas):
        raise ValueError("Ya existen datos en el destino; usa --salida con otra carpeta para conservarlos")
    carpeta.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for tabla in CANTIDADES:
        contenido = (json.dumps(datos[tabla], ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        (carpeta / f"{tabla}.json").write_bytes(contenido)
        hashes[f"{tabla}.json"] = hashlib.sha256(contenido).hexdigest()
    manifiesto = {
        "version": 1,
        "origen": "Generador local Python; no generado con Synthea",
        "datos_reales": False,
        "semilla": semilla,
        "fecha_corte": fecha_corte.isoformat(),
        "cantidades": {tabla: len(filas) for tabla, filas in datos.items()},
        "estados_citas": dict(sorted(Counter(c["estado"] for c in datos["citas"]).items())),
        "estados_solicitudes": dict(sorted(Counter(s["estado"] for s in datos["solicitudes"]).items())),
        "escenarios_por_seguimiento_de_origen": dict(Counter(ESCENARIOS[i % 6] for i in range(1000))),
        "sha256": hashes,
    }
    (carpeta / "manifiesto.json").write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifiesto


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path, default=Path(__file__).parent / "datos_sinteticos")
    parser.add_argument("--semilla", type=int, default=SEMILLA)
    parser.add_argument("--fecha-corte", type=date.fromisoformat, default=FECHA_CORTE)
    parser.add_argument("--validar", action="store_true", help="Valida los archivos existentes sin regenerarlos")
    args = parser.parse_args()
    try:
        if args.validar:
            manifiesto = json.loads((args.salida / "manifiesto.json").read_text(encoding="utf-8"))
            datos = {tabla: json.loads((args.salida / f"{tabla}.json").read_text(encoding="utf-8")) for tabla in CANTIDADES}
            validar_datos(datos, date.fromisoformat(manifiesto["fecha_corte"]))
            for tabla in CANTIDADES:
                archivo = f"{tabla}.json"
                actual = hashlib.sha256((args.salida / archivo).read_bytes()).hexdigest()
                if actual != manifiesto["sha256"][archivo]:
                    raise ValueError(f"El contenido de {archivo} difiere del manifiesto")
            print("Datos válidos: cantidades, relaciones, fechas y hashes correctos.")
        else:
            manifiesto = guardar(generar(args.semilla, args.fecha_corte), args.salida, args.semilla, args.fecha_corte)
            print(json.dumps(manifiesto["cantidades"], ensure_ascii=False))
            print(f"Datos guardados en {args.salida}")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
