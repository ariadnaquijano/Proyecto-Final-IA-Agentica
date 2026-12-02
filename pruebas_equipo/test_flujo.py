import asyncio
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

# El índice vectorial del manual usa vectores deterministas: sin descargar modelos ni usar la API.
os.environ.setdefault("EMBEDDINGS", "prueba")

import jsonschema
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import Field

import flujo_equipo
from flujo_equipo import procesar_caso, resumen_de_etapa, RAIZ
from revision import db, flujo


class Modelo(BaseLlm):
    model: str = 'guion_integracion'
    pasos: list = Field(default_factory=list)
    i: int = 0

    async def generate_content_async(self, llm_request, stream=False):
        paso = self.pasos[self.i] if self.i < len(self.pasos) else 'Fin.'
        self.i += 1
        parte = (types.Part(function_call=types.FunctionCall(name=paso[0], args=paso[1]))
                 if isinstance(paso, tuple) else types.Part(text=paso))
        yield LlmResponse(content=types.Content(role='model', parts=[parte]))


CASO = {'id_caso': 'INTEGRACION-01', 'id_paciente': 'P-0004', 'id_seguimiento': 'SEG-0004'}


def modelos(decision='proponer_tarea', defectuosa=False):
    reporte = {**CASO, 'conclusion': 'reprogramacion',
               'evidencia': [{'id': i, 'detalle': 'se sustituye por SQLite'} for i in ['CIT-09531','SOL-2955']],
               'datos_faltantes': []}
    propuesta = {**CASO, 'decision': decision,
                 'accion_propuesta': 'Verificar el resultado de SOL-2955.' if decision=='proponer_tarea' else None,
                 'motivo': 'Solicitud de reprogramación pendiente.',
                 'evidencia': ['CIT-09531','SOL-2955'], 'referencias': ['P3-A3'],
                 'accion': 'verificar_cita' if decision=='proponer_tarea' else None,
                 'registro_objetivo': {'tipo':'solicitud','id':'SOL-2955'} if decision=='proponer_tarea' else None,
                 'area_destino':None}
    if defectuosa:
        propuesta['registro_objetivo']['id'] = 'SOL-AJENA'
    pasos = [('recibir_caso', {'caso':''})]
    if decision=='proponer_tarea':
        pasos += [(h, {'id_caso':CASO['id_caso']}) for h in
                  ['citas_del_seguimiento','solicitudes_del_seguimiento','tareas_abiertas_del_paciente']]
        pasos += [('registrar_revision',{'id_caso':CASO['id_caso'],'veredicto':'coherente',
                    'razones':['La solicitud sigue pendiente.'],'advertencias':[]}),
                  ('registrar_tarea',{'id_caso':CASO['id_caso']})]
    return dict(modelo_ariadna=Modelo(pasos=[(h,{}) for h in ['consultar_contexto','consultar_citas','consultar_solicitudes']]+[json.dumps(reporte)]),
                modelo_bernardo=Modelo(pasos=[('buscar_procedimiento',{'pregunta':'reprogramacion disponibilidad solicitud'}),json.dumps(propuesta)]),
                modelo_nicolas=Modelo(pasos=pasos))


class FlujoTests(unittest.IsolatedAsyncioTestCase):
    async def test_aprobacion_rechazo_y_pendiente(self):
        for opcion, esperado in [(True,'aprobada'),(False,'rechazada'),(None,'pendiente_aprobacion')]:
            with self.subTest(opcion=opcion), tempfile.TemporaryDirectory() as tmp:
                ruta = Path(tmp)/'trabajo.db'
                def decidir(info):
                    c=db.conectar(ruta)
                    try: self.assertFalse(any(t['id_caso']==CASO['id_caso'] for t in flujo.tareas(c)))
                    finally: c.close()
                    return {'aprobar':opcion,'persona':'Revisora de prueba','comentario':'Decisión de prueba'}
                r=await procesar_caso(CASO,ruta_db=ruta,decidir=decidir if opcion is not None else None,**modelos())
                self.assertEqual(r['estado'],esperado,r)
                self.assertEqual(r['bernardo']['version_contrato'],'2.0')
                esquema=json.loads((RAIZ/'bernardo/contratos/v2/resultado.schema.json').read_text())
                jsonschema.validate(r['bernardo'],esquema)
                self.assertEqual(r['nicolas']['tarea'] is not None,opcion is True)
                if opcion is True:
                    r2=await procesar_caso(CASO,ruta_db=ruta,**modelos())
                    c=db.conectar(ruta)
                    try: self.assertEqual(len([t for t in flujo.tareas(c) if t['id_caso']==CASO['id_caso']]),1)
                    finally: c.close()

    async def test_revision_humana_llega_sin_aprobacion(self):
        with tempfile.TemporaryDirectory() as tmp:
            decidir=AsyncMock()
            r=await procesar_caso(CASO,ruta_db=Path(tmp)/'trabajo.db',decidir=decidir,**modelos('revision_humana'))
            self.assertEqual(r['estado'],'revision_humana',r)
            decidir.assert_not_called()

    async def test_objetivo_ajeno_detiene_antes_de_nicolas(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=modelos(defectuosa=True)
            r=await procesar_caso(CASO,ruta_db=Path(tmp)/'trabajo.db',**m)
            self.assertEqual((r['etapa'],r['estado']),('bernardo','revision_tecnica'))
            self.assertIsNone(r['nicolas'])
            self.assertEqual(m['modelo_nicolas'].i,0)

    async def test_error_de_ariadna_detiene_la_cadena(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=modelos()
            r=await procesar_caso({**CASO,'id_paciente':'P-INEXISTENTE'},ruta_db=Path(tmp)/'trabajo.db',**m)
            self.assertEqual(r['etapa'],'ariadna')
            self.assertIsNone(r['bernardo'])
            self.assertEqual(m['modelo_bernardo'].i,0)

    async def test_una_cadena_detenida_queda_en_la_bitacora(self):
        for cambios, opciones, etapa in (({'id_paciente': 'P-INEXISTENTE'}, {}, 'ariadna'),
                                         ({}, {'defectuosa': True}, 'bernardo')):
            with self.subTest(etapa=etapa), tempfile.TemporaryDirectory() as tmp:
                ruta = Path(tmp)/'trabajo.db'
                r = await procesar_caso({**CASO, **cambios}, ruta_db=ruta, **modelos(**opciones))
                self.assertEqual(r['etapa'], etapa)
                self.assertTrue(r['registrado_en_bitacora'])
                c = db.conectar(ruta)
                try:
                    filas = [dict(f) for f in c.execute("SELECT * FROM bitacora WHERE evento LIKE 'cadena_detenida:%'")]
                    self.assertFalse(any(t['id_caso'] == CASO['id_caso'] for t in flujo.tareas(c)))
                finally:
                    c.close()
                self.assertEqual([(f['id_caso'], f['evento']) for f in filas], [(CASO['id_caso'], f'cadena_detenida:{etapa}')])
                self.assertIn(r[etapa]['estado'], filas[0]['detalle'])

    async def test_avisar_recibe_el_trabajo_de_cada_agente(self):
        with tempfile.TemporaryDirectory() as tmp:
            vistos = []
            r = await procesar_caso(CASO, ruta_db=Path(tmp)/'trabajo.db', **modelos(),
                                    avisar=lambda etapa, parte: vistos.append((etapa, resumen_de_etapa(etapa, parte))))
        self.assertEqual([etapa for etapa, _ in vistos], ['ariadna', 'bernardo', 'nicolas'])
        uno, dos, tres = (resumen for _, resumen in vistos)
        self.assertEqual(uno['herramientas'], ['consultar_contexto', 'consultar_citas', 'consultar_solicitudes'])
        self.assertEqual((uno['conclusion'], uno['evidencia']), ('reprogramacion', ['CIT-09531', 'SOL-2955']))
        self.assertEqual((dos['decision'], dos['accion'], dos['referencias']), ('proponer_tarea', 'verificar_cita', ['P3-A3']))
        self.assertEqual(dos['consultas_al_manual'][0]['apartados'][0], 'P3-A3')
        self.assertIn(dos['consultas_al_manual'][0]['busqueda'], ('hibrida', 'terminos'))
        self.assertEqual((tres['estado'], tres['veredicto']), ('pendiente_aprobacion', 'coherente'))
        self.assertIn('registrar_revision', tres['herramientas'])
        self.assertEqual(r['estado'], 'pendiente_aprobacion')

    async def test_un_aviso_que_falla_no_detiene_la_cadena(self):
        def avisar(etapa, parte):
            raise BrokenPipeError('la terminal se cerró')
        with tempfile.TemporaryDirectory() as tmp:
            r = await procesar_caso(CASO, ruta_db=Path(tmp)/'trabajo.db', avisar=avisar, **modelos())
        self.assertEqual(r['estado'], 'pendiente_aprobacion')

    async def test_sin_modelo_los_tres_agentes_usan_el_mismo(self):
        bien = {'estado': 'ok', 'reporte': {}, 'propuesta': {}}
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {'MODELO_GEMINI': ' modelo-del-equipo '}), \
                patch.object(flujo_equipo, 'investigar_caso', AsyncMock(return_value=bien)) as uno, \
                patch.object(flujo_equipo, 'procesar_reporte', AsyncMock(return_value=bien)) as dos, \
                patch.object(flujo_equipo, 'revisar_propuesta', AsyncMock(return_value={'estado': 'revision_humana'})) as tres:
            await procesar_caso(CASO, ruta_db=Path(tmp)/'trabajo.db')
            await procesar_caso(CASO, ruta_db=Path(tmp)/'trabajo.db', modelo_bernardo='otro')
        self.assertEqual([m.await_args_list[0].kwargs['modelo'] for m in (uno, dos, tres)], ['modelo-del-equipo'] * 3)
        self.assertEqual([m.await_args_list[1].kwargs['modelo'] for m in (uno, dos, tres)],
                         ['modelo-del-equipo', 'otro', 'modelo-del-equipo'])
        self.assertEqual(uno.await_args.kwargs['max_llm_calls'], 12)
        with patch.dict(os.environ, {'MODELO_GEMINI': ''}):
            self.assertEqual(flujo_equipo.modelo_comun(), 'gemini-3.5-flash-lite')

    async def test_la_consola_muestra_que_hizo_cada_agente(self):
        import contextlib, io
        import ejecutar_equipo
        salida = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(salida):
            await procesar_caso(CASO, ruta_db=Path(tmp)/'trabajo.db', avisar=ejecutar_equipo.mostrar,
                                decidir=lambda info: {'aprobar': True, 'persona': 'Revisora de prueba', 'comentario': ''},
                                **modelos())
            await procesar_caso({**CASO, 'id_paciente': 'P-INEXISTENTE'}, ruta_db=Path(tmp)/'trabajo.db',
                                avisar=ejecutar_equipo.mostrar, **modelos())
        texto = salida.getvalue()
        for esperado in ('== Agente 1. Revisión de seguimiento: ok ==', 'herramientas: consultar_contexto, consultar_citas, consultar_solicitudes',
                         'conclusión: reprogramacion; evidencia: CIT-09531, SOL-2955',
                         '== Agente 2. Gestión de pendientes: ok ==', '-> P3-A3',
                         'decisión: proponer_tarea; acción: verificar_cita sobre solicitud SOL-2955',
                         '== Agente 3. Revisión y automatización: aprobada ==', 'veredicto: coherente',
                         'aprobada por Revisora de prueba', 'tokens: sin dato',
                         '== Agente 1. Revisión de seguimiento: error_entrada ==', 'error: caso_invalido'):
            self.assertIn(esperado, texto)

