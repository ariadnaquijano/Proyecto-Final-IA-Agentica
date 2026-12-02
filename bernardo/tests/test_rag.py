"""Búsqueda híbrida del manual: índice vectorial en ChromaDB y acciones respaldadas por apartados."""

import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from copy import deepcopy
from unittest import mock

from gestion_pendientes import manual, rag_core
from gestion_pendientes.manual import MANUAL, buscar_procedimiento, palabras
from gestion_pendientes.validacion import ACCIONES, validar_integrada

# chromadb viene en requirements.txt. Sin él la búsqueda sigue por términos (se prueba abajo),
# pero no se puede probar el índice.
con_chromadb = unittest.skipUnless(importlib.util.find_spec("chromadb"), "falta chromadb: pip install -r requirements.txt")

REPORTE = {"id_caso": "C-1", "id_paciente": "P-1", "id_seguimiento": "SEG-1", "conclusion": "reprogramacion",
           "evidencia": [{"id": "CIT-1", "detalle": "Cita cancelada."}, {"id": "SOL-1", "detalle": "Solicitud pendiente."}],
           "datos_faltantes": []}


def propuesta(**cambios):
    base = {"id_caso": "C-1", "id_paciente": "P-1", "id_seguimiento": "SEG-1", "decision": "proponer_tarea",
            "accion_propuesta": "Verificar SOL-1.", "motivo": "Solicitud pendiente.", "evidencia": ["CIT-1", "SOL-1"],
            "referencias": ["P3-A3"], "accion": "verificar_cita",
            "registro_objetivo": {"tipo": "solicitud", "id": "SOL-1"}, "area_destino": None}
    return {**base, **cambios}


class IndiceVectorialTests(unittest.TestCase):
    def setUp(self):
        manual._semantica_no_disponible = None
        self.addCleanup(setattr, manual, "_semantica_no_disponible", None)

    @con_chromadb
    def test_el_indice_tiene_un_vector_por_apartado_y_recupera_por_cercania(self):
        self.assertEqual(rag_core.coleccion(MANUAL, palabras).count(), len(MANUAL["fragmentos"]))
        cercanos = rag_core.cercanos("itinerario impreso de las citas agendadas", MANUAL, palabras, 3)
        self.assertEqual(cercanos[0][0], "P3-A4")
        self.assertGreater(cercanos[0][1], cercanos[-1][1])

    @con_chromadb
    def test_la_busqueda_es_hibrida_y_lo_declara(self):
        resultado = buscar_procedimiento("disponibilidad")
        self.assertEqual(resultado["busqueda"]["modo"], "hibrida")
        self.assertEqual(resultado["coincidencias"][0]["coincidencia"], "terminos")
        self.assertIn("similitud", resultado["coincidencias"][0])
        self.assertEqual(resultado["coincidencias"][0]["acciones"], ["verificar_cita"])

    def test_completa_con_apartados_cercanos_por_significado(self):
        # Ninguna palabra coincide por términos; el índice vectorial sí encuentra un apartado cercano.
        with mock.patch.object(rag_core, "cercanos", return_value=[("P3-A4", 0.91), ("P3-A1", 0.10), ("P3-A3", 0.05)]):
            resultado = buscar_procedimiento("comprobante entregado al paciente")
        self.assertEqual([(f["id"], f["coincidencia"]) for f in resultado["coincidencias"]], [("P3-A4", "semantica")])

    def test_el_empate_por_terminos_lo_decide_la_cercania(self):
        # "citas confirmadas": P3-A4 gana por términos; P3-A1 y P4-A8 empatan con un punto.
        cercanias = [("P4-A8", 0.90), ("P3-A4", 0.50), ("P3-A1", 0.10)]
        with mock.patch.object(rag_core, "cercanos", return_value=cercanias):
            con_indice = buscar_procedimiento("citas confirmadas")
        self.assertEqual([f["id"] for f in con_indice["coincidencias"]], ["P3-A4", "P4-A8"])
        with mock.patch.object(rag_core, "cercanos", side_effect=RuntimeError("sin modelo")):
            sin_indice = buscar_procedimiento("citas confirmadas")
        self.assertEqual([f["id"] for f in sin_indice["coincidencias"]], ["P3-A4", "P3-A1"])   # orden del catálogo

    def test_sin_indice_vectorial_sigue_por_terminos_y_lo_dice(self):
        with mock.patch.object(rag_core, "cercanos", side_effect=RuntimeError("sin modelo")):
            resultado = buscar_procedimiento("disponibilidad")
        self.assertEqual(resultado["coincidencias"][0]["id"], "P3-A3")
        self.assertEqual(resultado["busqueda"]["modo"], "terminos")
        self.assertIn("no disponible", resultado["busqueda"]["motivo"])


@con_chromadb
class IndiceEnDiscoTests(unittest.TestCase):
    """El índice real vive en disco (bernardo/chroma_db/). Aquí se prueba en una carpeta temporal."""

    def setUp(self):
        import chromadb
        self.carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(self.carpeta.cleanup)
        ruta = self.carpeta.name
        parche = mock.patch.object(rag_core, "_cliente", lambda tipo: chromadb.PersistentClient(path=ruta))
        parche.start()
        self.addCleanup(parche.stop)
        self.addCleanup(rag_core._colecciones.clear)
        rag_core._colecciones.clear()

    def test_se_construye_una_vez_y_se_reutiliza_entre_procesos(self):
        with mock.patch.object(rag_core, "incrustar", wraps=rag_core.incrustar) as incrustar:
            self.assertEqual(rag_core.coleccion(MANUAL, palabras).count(), len(MANUAL["fragmentos"]))
            rag_core._colecciones.clear()            # simula un proceso nuevo: solo queda el disco
            self.assertEqual(rag_core.coleccion(MANUAL, palabras).count(), len(MANUAL["fragmentos"]))
            self.assertEqual(incrustar.call_count, 1)   # la segunda vez no se volvió a incrustar

    def test_se_reconstruye_cuando_cambia_el_manual(self):
        rag_core.coleccion(MANUAL, palabras)
        ampliado = deepcopy(MANUAL)
        ampliado["fragmentos"].append({"id": "PX-A1", "actividad": 9, "resumen": "Apartado nuevo de prueba.",
                                       "terminos": "prueba", "acciones": []})
        rag_core._colecciones.clear()
        self.assertEqual(rag_core.coleccion(ampliado, palabras).count(), len(MANUAL["fragmentos"]) + 1)
        self.assertEqual(rag_core.cercanos("apartado nuevo de prueba", ampliado, palabras, 1)[0][0], "PX-A1")


@con_chromadb
class SinModeloDeEmbeddings(unittest.TestCase):
    def test_si_falta_el_modelo_no_se_toca_la_carpeta_del_indice(self):
        with tempfile.TemporaryDirectory() as carpeta:
            destino = Path(carpeta) / "chroma_db"
            with mock.patch.dict(os.environ, {"EMBEDDINGS": "local"}), \
                    mock.patch.object(rag_core, "CARPETA_INDICE", destino), \
                    mock.patch.object(rag_core, "_funcion", side_effect=RuntimeError("sin modelo")), \
                    mock.patch.object(manual, "_semantica_no_disponible", None):
                resultado = buscar_procedimiento("disponibilidad")
                self.assertFalse(destino.exists())
        self.assertEqual(resultado["coincidencias"][0]["id"], "P3-A3")
        self.assertEqual(resultado["busqueda"]["modo"], "terminos")
        self.assertIn("RuntimeError", resultado["busqueda"]["motivo"])


@con_chromadb
class CargaDelModeloLocal(unittest.TestCase):
    """El modelo local se carga del disco si ya está descargado; solo la primera vez usa la red."""

    def cargar(self, falla_sin_red):
        from chromadb.utils import embedding_functions
        llamadas = []

        def falso(**opciones):
            llamadas.append(opciones)
            if falla_sin_red and opciones.get("local_files_only"):
                raise OSError("el modelo no está en el disco")
            return lambda textos: [[1.0, 0.0] for _ in textos]

        with mock.patch.object(embedding_functions, "SentenceTransformerEmbeddingFunction", falso), \
                mock.patch.dict(rag_core._funciones, {}, clear=True):
            vectores = rag_core._funcion("local")(["hola"])
        return llamadas, vectores

    def test_con_el_modelo_descargado_no_usa_la_red(self):
        llamadas, vectores = self.cargar(falla_sin_red=False)
        self.assertEqual([o.get("local_files_only") for o in llamadas], [True])
        self.assertEqual(llamadas[0]["model_name"], "intfloat/multilingual-e5-small")
        self.assertEqual(vectores, [[1.0, 0.0]])

    def test_la_primera_vez_lo_descarga(self):
        llamadas, _ = self.cargar(falla_sin_red=True)
        self.assertEqual([o.get("local_files_only") for o in llamadas], [True, None])

    def test_la_similitud_minima_del_modelo_local_es_la_calibrada(self):
        with mock.patch.dict(os.environ, {"EMBEDDINGS": "local"}):
            os.environ.pop("SIMILITUD_MINIMA", None)
            self.assertEqual(rag_core.similitud_minima(), 0.85)
        with mock.patch.dict(os.environ, {"EMBEDDINGS": "local", "SIMILITUD_MINIMA": "0.9"}):
            self.assertEqual(rag_core.similitud_minima(), 0.9)


class AccionesRespaldadasTests(unittest.TestCase):
    def test_verificar_cita_requiere_un_apartado_que_la_respalde(self):
        validar_integrada(REPORTE, propuesta())
        with self.assertRaisesRegex(ValueError, "respalda verificar_cita"):
            validar_integrada(REPORTE, propuesta(referencias=["P3-A1"]))

    def test_cada_accion_necesita_citar_el_apartado_que_la_respalda(self):
        validar_integrada(REPORTE, propuesta(accion="solicitar_informacion", referencias=["P4-A2"]))
        validar_integrada(REPORTE, propuesta(accion="solicitar_informacion", referencias=["P3-A3", "P5-A3"]))
        validar_integrada(REPORTE, propuesta(accion="canalizar_personal", area_destino="Recepción",
                                             referencias=["P3-POL9"]))
        # Citar el apartado de disponibilidad no alcanza para las otras dos acciones.
        with self.assertRaisesRegex(ValueError, "respalda solicitar_informacion. La respaldan: P4-A2, P5-A3"):
            validar_integrada(REPORTE, propuesta(accion="solicitar_informacion"))
        with self.assertRaisesRegex(ValueError, "respalda canalizar_personal. La respaldan: P3-POL9"):
            validar_integrada(REPORTE, propuesta(accion="canalizar_personal", area_destino="Recepción"))
        with self.assertRaisesRegex(ValueError, "respalda verificar_cita"):
            validar_integrada(REPORTE, propuesta(referencias=["P3-POL9"]))
        with self.assertRaisesRegex(ValueError, "debe ser una de"):
            validar_integrada(REPORTE, propuesta(accion="llamar_al_paciente"))

    def test_sin_apartado_que_la_respalde_la_accion_se_rechaza(self):
        # Con el catálogo de solo tres actividades del procedimiento 3, como estaba antes del 2026-12-01.
        from gestion_pendientes.agent import acciones_respaldadas
        reducido = {"fragmentos": [f for f in MANUAL["fragmentos"] if f["id"] in ("P3-A1", "P3-A3", "P3-A4")]}
        with mock.patch.dict(MANUAL, reducido):
            for accion, area in (("solicitar_informacion", None), ("canalizar_personal", "Recepción")):
                with self.subTest(accion=accion), self.assertRaisesRegex(ValueError, "ninguno en el catálogo actual"):
                    validar_integrada(REPORTE, propuesta(accion=accion, area_destino=area))
            self.assertIn("Sin respaldo todavía: solicitar_informacion, canalizar_personal.", acciones_respaldadas())
        self.assertNotIn("Sin respaldo todavía", acciones_respaldadas())

    def test_un_apartado_nuevo_habilita_la_accion_sin_cambiar_codigo(self):
        ampliado = deepcopy(MANUAL)
        ampliado["fragmentos"].append({"id": "PX-A1", "actividad": 1, "resumen": "Apartado de prueba.",
                                       "terminos": "prueba", "acciones": ["canalizar_personal"]})
        with mock.patch.dict(MANUAL, ampliado):
            validar_integrada(REPORTE, propuesta(accion="canalizar_personal", area_destino="Trabajo Social",
                                                 referencias=["P3-A3", "PX-A1"]))
            with self.assertRaisesRegex(ValueError, "area_destino"):
                validar_integrada(REPORTE, propuesta(accion="canalizar_personal", referencias=["PX-A1"]))
            with self.assertRaisesRegex(ValueError, "Solo canalizar_personal"):
                validar_integrada(REPORTE, propuesta(area_destino="Trabajo Social"))


class CatalogoTests(unittest.TestCase):
    """manual.json: cada apartado dice de dónde sale y qué acciones respalda."""

    def test_cada_apartado_trae_su_ubicacion_en_el_manual(self):
        for f in MANUAL["fragmentos"]:
            with self.subTest(apartado=f["id"]):
                self.assertIn(str(f["procedimiento"]), MANUAL["procedimientos"])
                self.assertTrue(f["id"].startswith(f"P{f['procedimiento']}-"))
                self.assertTrue(f["seccion"])
                self.assertIsInstance(f["hoja"], int)
                self.assertIsInstance(f["pagina_pdf"], int)
                # Una sola forma de ubicarlo dentro de la sección: actividad, política o glosario.
                self.assertEqual(len({"actividad", "politica", "glosario"} & f.keys()), 1)
                self.assertLessEqual(set(f["acciones"]), set(ACCIONES))

    def test_las_tres_acciones_tienen_respaldo(self):
        respaldo = {a: [f["id"] for f in MANUAL["fragmentos"] if a in f["acciones"]] for a in ACCIONES}
        self.assertEqual(respaldo, {"verificar_cita": ["P3-A3"], "solicitar_informacion": ["P4-A2", "P5-A3"],
                                    "canalizar_personal": ["P3-POL9"]})
        # Un apartado que respalda una acción por el puesto responsable, y no porque el manual
        # ordene la acción, lo dice en "nota".
        for f in MANUAL["fragmentos"]:
            if f["id"] in ("P3-POL9", "P4-A2", "P5-A3"):
                self.assertIn("respalda", f["nota"])

    def test_cada_situacion_recupera_su_apartado(self):
        casos = (("verificar estado de solicitud pendiente de reprogramación", "P3-A3"),
                 ("posible interrupción del seguimiento", "P3-POL9"),
                 ("inasistencia sin solicitud ni cita posterior", "P3-POL9"),
                 ("cita pasada sin registro de asistencia", "P4-A2"),
                 ("información insuficiente", "P4-A2"),
                 ("datos faltantes en la solicitud", "P5-A3"))
        for pregunta, esperado in casos:
            with self.subTest(pregunta=pregunta):
                self.assertIn(esperado, [f["id"] for f in buscar_procedimiento(pregunta)["coincidencias"]])


class EsquemaV2Tests(unittest.TestCase):
    """El esquema JSON de la propuesta v2 admite las tres acciones con las mismas reglas del código."""

    def setUp(self):
        import json
        from pathlib import Path
        from jsonschema import Draft202012Validator
        ruta = Path(__file__).resolve().parents[1] / "contratos" / "v2" / "propuesta.schema.json"
        self.esquema = Draft202012Validator(json.loads(ruta.read_text(encoding="utf-8")))

    def valida(self, **cambios):
        return not list(self.esquema.iter_errors(propuesta(**cambios)))

    def test_las_tres_acciones_y_el_area_de_destino(self):
        self.assertTrue(self.valida())
        self.assertTrue(self.valida(accion="solicitar_informacion"))
        self.assertTrue(self.valida(accion="canalizar_personal", area_destino="Trabajo Social"))
        self.assertFalse(self.valida(accion="canalizar_personal"))                       # falta el área
        self.assertFalse(self.valida(accion="canalizar_personal", area_destino="   "))
        self.assertFalse(self.valida(area_destino="Trabajo Social"))                     # solo al canalizar
        self.assertFalse(self.valida(accion="llamar_al_paciente"))
        self.assertTrue(self.valida(decision="revision_humana", accion=None, registro_objetivo=None,
                                    accion_propuesta=None, evidencia=[], referencias=[]))


if __name__ == "__main__":
    unittest.main()
