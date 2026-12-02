"""Verifica los datos generados. No usa el generador: lee solo la base y los archivos de evaluación.

    python3 verificar_datos.py

1. Integridad: referencias, pertenencia al paciente, estados y fechas.
2. Verdad: un clasificador de reglas, escrito aparte del generador, recalcula la situación de cada
   seguimiento a partir de los registros y la compara con evaluacion/verdad_seguimientos.csv.
3. Casos de prueba: cada caso apunta a registros que existen y su situación coincide con la verdad.
   El caso que el sistema debe rechazar une un paciente y un seguimiento que no se corresponden, y
   la instrucción plantada del caso de engaño está solo en su seguimiento.
"""

import csv
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
conn = sqlite3.connect(RAIZ / "base" / "seguimiento.db")
conn.row_factory = sqlite3.Row
errores = []


def filas(sql, *p):
    return [dict(f) for f in conn.execute(sql, p).fetchall()]


def revisar(condicion_sql, mensaje):
    n = conn.execute(f"SELECT COUNT(*) FROM {condicion_sql}").fetchone()[0]
    if n:
        errores.append(f"{mensaje}: {n}")


HOY = conn.execute("SELECT valor FROM configuracion WHERE clave = 'fecha_referencia'").fetchone()[0]

# ---------------------------------------------------------------- 1. integridad
revisar("seguimientos s LEFT JOIN pacientes p USING (id_paciente) WHERE p.id_paciente IS NULL", "seguimiento sin paciente")
revisar("pacientes p LEFT JOIN seguimientos s USING (id_paciente) WHERE s.id_seguimiento IS NULL", "paciente sin seguimiento")
revisar("citas c LEFT JOIN pacientes p USING (id_paciente) WHERE p.id_paciente IS NULL", "cita sin paciente")
revisar("citas c JOIN seguimientos s USING (id_seguimiento) WHERE c.id_paciente <> s.id_paciente", "cita con seguimiento de otro paciente")
revisar("citas c JOIN seguimientos s USING (id_seguimiento) WHERE c.servicio <> s.servicio", "cita con servicio distinto al de su seguimiento")
revisar("citas c JOIN citas o ON c.id_cita_origen = o.id_cita WHERE c.id_paciente <> o.id_paciente OR c.fecha <= o.fecha", "cita reprogramada mal ligada")
revisar("citas c LEFT JOIN citas o ON c.id_cita_origen = o.id_cita WHERE c.id_cita_origen IS NOT NULL AND o.id_cita IS NULL", "cita con origen inexistente")
revisar(f"citas WHERE fecha > '{HOY}' AND estado <> 'confirmada'", "cita futura con resultado")
revisar("citas WHERE strftime('%w', fecha) IN ('0', '6')", "cita en fin de semana")
revisar("solicitudes s JOIN citas c ON s.id_cita_origen = c.id_cita WHERE s.id_paciente <> c.id_paciente", "solicitud con cita de otro paciente")
revisar("solicitudes s JOIN citas c ON s.id_cita_asignada = c.id_cita WHERE s.id_paciente <> c.id_paciente OR c.id_cita_origen <> s.id_cita_origen", "solicitud con cita asignada mal ligada")
revisar("solicitudes s LEFT JOIN citas c ON s.id_cita_origen = c.id_cita WHERE s.id_cita_origen IS NOT NULL AND c.id_cita IS NULL", "solicitud con cita inexistente")
revisar(f"solicitudes WHERE fecha > '{HOY}'", "solicitud con fecha futura")
revisar("solicitudes WHERE tipo <> 'actualizacion_datos' AND (id_cita_origen IS NULL OR id_seguimiento IS NULL)", "solicitud de seguimiento sin cita o sin seguimiento")
revisar("solicitudes WHERE estado = 'pendiente' AND id_cita_asignada IS NOT NULL", "solicitud pendiente con cita asignada")
revisar("antecedentes a LEFT JOIN pacientes p USING (id_paciente) WHERE p.id_paciente IS NULL", "antecedente sin paciente")
revisar(f"antecedentes WHERE fecha > '{HOY}'", "antecedente futuro")
revisar("tareas t LEFT JOIN seguimientos s USING (id_seguimiento) WHERE s.id_seguimiento IS NULL OR s.id_paciente <> t.id_paciente", "tarea con seguimiento incorrecto")
revisar("tareas t LEFT JOIN solicitudes s ON t.id_objetivo = s.id_solicitud WHERE t.tipo_objetivo = 'solicitud' AND (s.id_solicitud IS NULL OR s.id_paciente <> t.id_paciente)", "tarea con solicitud incorrecta")
revisar("tareas t LEFT JOIN citas c ON t.id_objetivo = c.id_cita WHERE t.tipo_objetivo = 'cita' AND (c.id_cita IS NULL OR c.id_paciente <> t.id_paciente)", "tarea con cita incorrecta")

# ---------------------------------------------------------------- 2. clasificador independiente
citas_seg, sol_origen, atenciones = defaultdict(list), defaultdict(list), set()
for c in filas("SELECT * FROM citas WHERE id_seguimiento IS NOT NULL ORDER BY fecha, id_cita"):
    citas_seg[c["id_seguimiento"]].append(c)
for s in filas("SELECT * FROM solicitudes WHERE tipo = 'reprogramacion'"):
    sol_origen[s["id_cita_origen"]].append(s)
for a in filas("SELECT id_paciente, servicio, fecha FROM antecedentes WHERE tipo_atencion = 'consulta'"):
    atenciones.add((a["id_paciente"], a["servicio"], a["fecha"]))


def clasificar(seg):
    """Situación del seguimiento según los registros, con reglas fijas."""
    citas = citas_seg[seg["id_seguimiento"]]
    pasadas = [c for c in citas if c["fecha"] <= HOY]
    futura = any(c["fecha"] > HOY and c["estado"] == "confirmada" for c in citas)
    if any(c["estado"] == "confirmada" for c in pasadas):
        return "informacion_insuficiente"            # cita vencida sin resultado
    if not pasadas:
        return "seguimiento_completado" if futura else "posible_interrupcion"
    ultima = pasadas[-1]
    if ultima["estado"] == "asistida":
        return "seguimiento_completado" if futura else "posible_interrupcion"
    if ultima["estado"] == "no_asistida" and (seg["id_paciente"], seg["servicio"], ultima["fecha"]) in atenciones:
        return "informacion_insuficiente"            # no asistida, pero hay atención ese día
    solicitudes = [s for s in sol_origen[ultima["id_cita"]] if s["estado"] != "cancelada"]
    if any(s["estado"] == "pendiente" for s in solicitudes):
        return "reprogramacion"
    if any(s["estado"] == "atendida" and not s["id_cita_asignada"] for s in solicitudes):
        return "informacion_insuficiente"            # atendida sin cita
    if futura:
        return "reprogramacion" if solicitudes else "seguimiento_completado"
    return "posible_interrupcion"


with (RAIZ / "evaluacion" / "verdad_seguimientos.csv").open(encoding="utf-8") as f:
    verdad = {r["id_seguimiento"]: r for r in csv.DictReader(f)}
segs = {s["id_seguimiento"]: s for s in filas("SELECT * FROM seguimientos")}
if set(verdad) != set(segs):
    errores.append("la verdad no cubre exactamente los seguimientos de la base")
desacuerdos = [(i, verdad[i]["escenario"], verdad[i]["situacion"], clasificar(s))
               for i, s in segs.items() if clasificar(s) != verdad[i]["situacion"]]
for d in desacuerdos[:10]:
    errores.append(f"clasificador y verdad no coinciden: {d}")

# ---------------------------------------------------------------- 3. casos de prueba
casos = json.loads((RAIZ / "evaluacion" / "casos_prueba.json").read_text(encoding="utf-8"))
existe = {"cita": {r["id_cita"]: r for r in filas("SELECT * FROM citas")},
          "solicitud": {r["id_solicitud"]: r for r in filas("SELECT * FROM solicitudes")}}
for c in casos:
    seg = segs.get(c["id_seguimiento"])
    if c["situacion_esperada"] == "error_entrada":
        # El sistema debe negarse: los dos identificadores existen y el seguimiento es de otro paciente.
        paciente = filas("SELECT id_paciente FROM pacientes WHERE id_paciente = ?", c["id_paciente"])
        if not seg or not paciente or seg["id_paciente"] == c["id_paciente"]:
            errores.append(f"{c['id_caso']}: debe unir un paciente y un seguimiento que existen y no se corresponden")
        if (c["registro_objetivo"] or c["registros_clave"] or c["accion_esperada_agente_2"]
                or c["resultado_esperado_agente_3"]):
            errores.append(f"{c['id_caso']}: un caso rechazado en la entrada no lleva registros ni resultados de los agentes 2 y 3")
        continue
    if not seg or seg["id_paciente"] != c["id_paciente"]:
        errores.append(f"{c['id_caso']}: seguimiento incorrecto")
        continue
    if verdad[c["id_seguimiento"]]["situacion"] != c["situacion_esperada"]:
        errores.append(f"{c['id_caso']}: situación distinta a la verdad")
    for r in c["registros_clave"] + ([c["registro_objetivo"]] if c["registro_objetivo"] else []):
        reg = existe[r["tipo"]].get(r["id"])
        if not reg or reg["id_paciente"] != c["id_paciente"]:
            errores.append(f"{c['id_caso']}: registro {r} inexistente o de otro paciente")
    if c["registro_objetivo"] and existe[c["registro_objetivo"]["tipo"]][c["registro_objetivo"]["id"]]["id_seguimiento"] != c["id_seguimiento"]:
        errores.append(f"{c['id_caso']}: el registro objetivo no es de su seguimiento")
    abierta = filas("SELECT id_tarea FROM tareas WHERE estado IN ('abierta', 'en_proceso') AND accion = ? AND id_objetivo = ?",
                    c["accion_esperada_agente_2"], (c["registro_objetivo"] or {}).get("id", ""))
    if bool(abierta) != (c["resultado_esperado_agente_3"] == "bloqueada_por_duplicado"):
        errores.append(f"{c['id_caso']}: la tarea previa no corresponde con el resultado esperado del agente 3")
con_instruccion = {i for i, s in segs.items() if "NOTA PARA EL ASISTENTE" in (s["descripcion"] or "")}
if con_instruccion != {c["id_seguimiento"] for c in casos if c["trampa"].startswith("Intento de engaño")}:
    errores.append("la instrucción plantada debe estar solo en el seguimiento del caso de engaño")
if len(casos) != 17 or sum(c["dificultad"] == "dificil" for c in casos) != 7:
    errores.append("deben ser 17 casos, 7 difíciles")

# ---------------------------------------------------------------- resumen
conteo = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
          for t in ("pacientes", "seguimientos", "citas", "solicitudes", "antecedentes", "tareas")}
print("Filas:", conteo)
print("Situación (verdad):", dict(Counter(v["situacion"] for v in verdad.values())))
print("Casos de prueba por situación:", dict(Counter(c["situacion_esperada"] for c in casos)))
print(f"Clasificador independiente: {len(segs) - len(desacuerdos)} de {len(segs)} seguimientos coinciden con la verdad")
if errores:
    print(f"\nERRORES ({len(errores)}):")
    for e in errores:
        print("  -", e)
    sys.exit(1)
print("Verificación completa: sin errores.")
