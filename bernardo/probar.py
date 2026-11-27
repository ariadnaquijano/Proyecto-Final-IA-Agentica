"""Búsqueda local y comprobación de salidas antes de pasarlas a Nicolás."""
import argparse
import json
from pathlib import Path

from gestion_pendientes.manual import buscar_procedimiento
from gestion_pendientes.validacion import cargar_json, validar


def leer(ruta):
    return cargar_json(Path(ruta).read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    opciones = parser.add_mutually_exclusive_group()
    opciones.add_argument("--buscar", metavar="PREGUNTA")
    opciones.add_argument("--validar", nargs=2, metavar=("REPORTE", "PROPUESTA"))
    args = parser.parse_args()
    try:
        if args.buscar is not None:
            print(json.dumps(buscar_procedimiento(args.buscar), ensure_ascii=False, indent=2))
        elif args.validar:
            validar(*map(leer, args.validar))
            print("Formato e identificadores válidos.")
        else:
            carpeta = Path(__file__).parent / "ejemplos"
            rutas = sorted(carpeta.glob("*_ari.json"))
            if not rutas:
                raise ValueError("No se encontraron reportes de ejemplo")
            for ruta in rutas:
                salida = leer(ruta.with_name(ruta.name.replace("_ari", "_esperado")))
                validar(leer(ruta), salida)
                print(f"{salida['id_caso']} → {salida['decision']} (ejemplo esperado validado)")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
