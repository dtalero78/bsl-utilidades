"""Informe de condiciones de salud: contenido del art. 20 de la Res. 1843/2025, privacidad y acceso."""
import io
import os
import re
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import informe_salud as S  # noqa: E402


def historia(i, **k):
    return {'_id': f'o{i}', 'numeroId': f'99000{i}', 'primerNombre': f'NOMBRESECRETO{i}', 'primerApellido': 'APELLIDOSECRETO',
            'atendido': 'ATENDIDO', 'cargo': 'AGENTE', 'fechaAtencion': f'2026-05-{i % 27 + 1:02d}', 'mdDx1': '', 'mdDx2': '', **k}


def form(i, **k):
    return {'wix_id': f'o{i}', 'genero': 'FEMENINO', 'edad': 30, 'hijos': 1, 'dolor_espalda': 'NO', **k}


def armar(hs, fs=(), aud=(), vis=(), voz=(), lab=()):
    return S.preparar_personas(hs, fs, aud, vis, voz, lab)


def completo(n=20):
    hs = [historia(i, cargo='AGENTE' if i < n * .6 else 'COORDINADOR', mdDx1='LUMBALGIA M545' if i < n * .2 else '') for i in range(n)]
    fs = [form(i, estrato=str(i % 6 + 1), personas_hogar='4', riesgos_actuales='biomecanico,psicosocial' if i < n * .6 else 'ninguno',
               riesgos_anteriores='fisico', dolor_espalda='SI' if i < n * .45 else 'NO', enfermedades_laborales='SI' if i < n * .1 else 'NO') for i in range(n)]
    aud = [{'orden_id': f'o{i}', 'diagnostico_od': 'NORMAL', 'diagnostico_oi': 'HIPOACUSIA LEVE' if i < n * .15 else 'NORMAL'} for i in range(n)]
    return hs, fs, aud


def test_trae_los_ocho_literales():
    hs, fs, aud = completo(60)
    r = S.construir_informe(armar(hs, fs, aud))
    assert r['estrato'] and r['hogar']                                   # a
    assert r['antecedentes'][0]['corto'] == 'Físico' and r['evento_laboral'] == 10  # b
    agente = next(c for c in r['por_cargo'] if c['cargo'] == 'Agente')
    coord = next(c for c in r['por_cargo'] if c['cargo'] == 'Coordinador')
    assert agente['riesgos']['biomecanico'] == 100 and coord['riesgos']['biomecanico'] is None   # c, por oficio
    assert agente['sintoma_osteo'] == 75
    assert r['sintomas'][0] == {'nombre': 'Dolor de espalda', 'porcentaje': 45}  # d
    assert next(p for p in r['pruebas'] if p['nombre'] == 'Audiometría')['filas'][1]['porcentaje'] == 15  # e
    assert r['diagnosticos'][0]['nombre'].startswith('LUMBALGIA')       # f
    assert any('dolor de espalda (45,0 %)' in a for a in r['analisis'])  # g
    assert any(x['motivo'].startswith('Osteomuscular: 20,0 %') for x in r['recomendaciones'])  # h
    assert r['limitaciones'] == []


def test_lo_que_no_se_pregunto_se_dice_y_no_se_inventa():
    r = S.construir_informe(armar([historia(i) for i in range(10)], [form(i) for i in range(10)]))
    assert not r['hay_estrato'] and not r['hay_exposicion'] and not r['hay_antecedentes']
    assert r['exposicion'] == [] and len(r['limitaciones']) == 4


def test_ningun_dato_individual():
    hs, fs, aud = completo()
    texto = repr(S.construir_informe(armar(hs, fs, aud)))
    assert 'SECRETO' not in texto and '99000' not in texto


def test_grupo_pequeno_no_publica_salud():
    r = S.construir_informe(armar([historia(i, mdDx1='ASMA') for i in range(4)], [form(i) for i in range(4)]))
    assert r['detalle'] is False and 'diagnosticos' not in r and 'ASMA' not in repr(r)


def test_condicion_de_menos_de_tres_se_agrupa():
    hs = [historia(i, mdDx1='VITILIGO' if i < 2 else 'SOBREPESO' if i < 8 else '') for i in range(20)]
    r = S.construir_informe(armar(hs))
    assert 'VITILIGO' not in repr(r)
    assert r['diagnosticos'][-1]['porcentaje'] is None


@pytest.mark.parametrize('tamanos', [(12, 3), (12, 6, 2), (3, 2), (5, 5, 5), (2, 1)])
def test_ningun_cargo_publicado_tiene_menos_del_minimo(tamanos):
    hs, i = [], 0
    for c, n in enumerate(tamanos):
        for _ in range(n):
            hs.append(historia(i, cargo=f'CARGO {chr(65 + c)}')); i += 1
    personas = armar(hs)
    grupos = S.agrupar_por_cargo(personas)
    assert sum(len(g) for _, g in grupos) == len(personas)
    if len(personas) >= S.MINIMO_GRUPO:
        assert min(len(g) for _, g in grupos) >= S.MINIMO_GRUPO


def test_una_persona_cuenta_una_vez_y_solo_terminadas():
    hs = [historia(1, fechaAtencion='2026-01-01', cargo='VIEJO'), historia(1, _id='o9', fechaAtencion='2026-06-01', cargo='NUEVO'),
          historia(2, atendido='PENDIENTE')]
    assert [h['cargo'] for h in S.una_por_persona(hs)] == ['NUEVO']


def test_diagnosticos():
    assert S.diagnosticos_de({'mdDx1': 'OBESIDAD CONSTITUCIONAL, E66.8; Dorsalgia', 'mdDx2': 'DORSALGIA'}) == ['OBESIDAD CONSTITUCIONAL, E66.8', 'DORSALGIA']
    assert S.diagnosticos_de({'mdDx1': 'EXAMEN DE PREEMPLEO Z021', 'mdDx2': 'Z100; ADULTO SANO SIN LIMITACIONES FUNCIONALES.'}) == []


@pytest.mark.parametrize('dx,esperado', [
    ('SÍNDROME DE TÚNEL CARPIANO', ['osteomuscular']), ('HIPOACUSIA NEUROSENSORIAL BILATERAL', ['auditivo']),
    ('PÉRDIDA AUDITIVA INDUCIDA POR RUIDO', ['auditivo']), ('TRASTORNO DE ANSIEDAD GENERALIZADA', ['mental']),
    ('OTRAS ENFERMEDADES DE LAS CUERDAS VOCALES J383', ['respiratorio']), ('OTROS TRASTORNOS DE LA VISION BINOCULAR H533', ['visual']),
    ('TRASTORNO DE LA REFRACCION  NO ESPECIFICADO H527', ['visual']), ('SOBREPESO', ['peso']), ('MIGRAÑA', [])])
def test_sistemas(dx, esperado):
    assert S.sistemas_de(dx) == esperado


def test_audiometria():
    tonos = lambda v: {f'aereo_{o}_{f}': v for o in ('od', 'oi') for f in (500, 1000, 2000, 3000)}
    assert S.clasificar_audiometria(tonos(15)) == 'normal'
    assert S.clasificar_audiometria({**tonos(15), 'aereo_oi_500': 60, 'aereo_oi_1000': 60}) == 'leve'
    assert S.clasificar_audiometria({'diagnostico_od': 'NORMAL', 'diagnostico_oi': 'HIPOACUSIA SEVERA'}) == 'moderada'
    assert S.clasificar_audiometria({}) is None
    assert S.clasificar_audiometria(tonos(0)) == 'normal'


def test_visual_riesgos_imc():
    assert S.clasificar_visual({'diagnostico': 'AMETROPIA CON CORRECCIÓN'}) == 'corregida'
    assert S.clasificar_visual({'diagnostico': 'AMETROPIA PARCIALMENTE CORREGIDA'}) == 'alterada'
    assert S.clasificar_visual({'concepto': 'Aceptable'}) == 'normal'
    assert S.riesgos_de(None) is None and S.riesgos_de('') is None and S.riesgos_de('ninguno') == set()
    assert S.riesgos_de('fisico,inventado') == {'fisico'}
    assert round(S.imc_de({'peso': '70', 'talla': '170'}, {}), 1) == 24.2
    assert S.imc_de({'peso': '70', 'talla': '1'}, {'peso': 70, 'estatura': '1.70'}) is not None


# ------------------------------------------------------------ aplicación

@pytest.fixture(scope='module')
def app():
    os.environ.setdefault('GOOGLE_CREDENTIALS_BASE64', 'dummy-credentials')
    os.environ['SESION_SIN_HTTPS'] = '1'
    import descargar_bsl
    descargar_bsl.app.testing = True
    return descargar_bsl


@pytest.fixture
def con_datos(app, monkeypatch):
    hs, fs, aud = completo()
    datos = {'empresa': {'empresa': 'EMPRESA <b>PRUEBA</b>', 'nit': '1'}, 'historias': hs, 'formularios': fs, 'audios': aud, 'visuales': [],
             'voces': [], 'laboratorios': []}
    monkeypatch.setattr(app.informe_datos, 'traer', lambda *a: datos)
    monkeypatch.setattr(app.informe_datos, 'cuenta', lambda i: {'rol': 'admin', 'estado': 'aprobado'})
    return datos


def cliente(app, dentro=True, vence=3600):
    c = app.app.test_client()
    if dentro:
        with c.session_transaction() as s:
            s['informe_usuario'] = {'id': 1, 'nombre': 'x', 'vence': time.time() + vence}
    return c


PERIODO = {'codEmpresa': 'X', 'fechaInicio': '2026-01-01', 'fechaFin': '2026-12-31'}


@pytest.mark.parametrize('dentro,vence', [(False, 0), (True, -1)])
def test_sin_sesion_no_sale_nada(app, con_datos, dentro, vence):
    c = cliente(app, dentro, vence)
    assert c.get('/api/informe-condiciones-salud', query_string=PERIODO).status_code == 401
    assert c.post('/api/generar-pdf-informe', json=PERIODO).status_code == 401
    assert c.post('/api/informe-recomendaciones-ia', json={'tipo': 'genero'}).status_code == 401
    assert c.get('/informes.html').status_code == 302


def test_la_sesion_del_chat_no_abre_el_informe(app, con_datos):
    c = app.app.test_client()
    with c.session_transaction() as s:
        s['logged_in'] = True
    assert c.get('/api/informe-condiciones-salud', query_string=PERIODO).status_code == 401


class Respuesta:
    def __init__(self, status, cuerpo):
        self.status_code, self._c = status, cuerpo

    def json(self):
        return self._c


@pytest.mark.parametrize('usuario,codigo', [
    ({'rol': 'admin', 'tenant_id': 'bsl'}, 200), ({'rol': 'empleado', 'tenant_id': 'bsl'}, 200),
    ({'rol': 'empresa', 'tenant_id': 'bsl'}, 403), ({'rol': 'admin', 'tenant_id': 'ipsVip'}, 403), ({}, 403), ({'rol': 'medico', 'tenant_id': 'bsl'}, 403),
    ({'rol': 'admin', 'tenant_id': 'bsl', 'soloRevisar': True}, 403), ({'rol': 'empleado', 'tenant_id': 'bsl', 'verDesde': '2026-01-01'}, 403)])
def test_solo_entra_el_personal_de_bsl(app, monkeypatch, usuario, codigo):
    monkeypatch.setattr(app.informe_acceso.requests, 'post', lambda *a, **k: Respuesta(200, {'success': True, 'usuario': usuario}))
    c = app.app.test_client()
    assert c.post('/api/informes/entrar', json={'email': 'a@b.co', 'password': 'x'}).status_code == codigo
    assert c.get('/informes.html').status_code == (200 if codigo == 200 else 302)


def test_intentos_fallidos_se_frenan(app, monkeypatch):
    monkeypatch.setattr(app.informe_acceso.requests, 'post', lambda *a, **k: Respuesta(401, {'success': False, 'message': 'Credenciales inválidas'}))
    c = app.app.test_client()
    codigos = [c.post('/api/informes/entrar', json={'email': 'freno@b.co', 'password': 'x'}).status_code for _ in range(9)]
    assert codigos == [401] * 8 + [429]


def test_datos_y_fechas(app, con_datos):
    c = cliente(app)
    r = c.get('/api/informe-condiciones-salud', query_string=PERIODO)
    assert r.status_code == 200 and r.json['totalAtenciones'] == 20 and r.headers['Cache-Control'] == 'no-store'
    assert 'Access-Control-Allow-Origin' not in r.headers
    assert c.get('/api/informe-condiciones-salud', query_string={**PERIODO, 'fechaFin': 'x'}).status_code == 400
    assert c.get('/api/informe-condiciones-salud', query_string={**PERIODO, 'fechaFin': '2025-01-01'}).status_code == 400


def test_pdf_sin_nombres_y_con_todos_los_literales(app, con_datos):
    from pypdf import PdfReader
    r = cliente(app).post('/api/generar-pdf-informe', json={**PERIODO, 'exposicionEmpresa': 'Ruido <script>', 'analisisMedico': 'ANALISISPROPIO'})
    assert r.status_code == 200
    texto = ' '.join(' '.join(p.extract_text() for p in PdfReader(io.BytesIO(r.data)).pages).split())
    for literal in ('a Información sociodemográfica', 'b Antecedentes de exposición', 'c Exposición laboral actual', 'd Sintomatología',
                    'e Resultados generales', 'f Diagnósticos', 'g Análisis', 'h Recomendaciones'):
        assert literal in texto, literal
    assert 'SECRETO' not in texto and not re.search(r'99000\d', texto)
    assert 'Ruido <script>' in texto and 'ANALISISPROPIO' in texto and 'EMPRESA <b>PRUEBA</b>' in texto
    assert 'no elegible' not in texto.lower()


def test_el_pdf_no_publica_direcciones_ni_documentos(app):
    ciudades = ['BOGOTÁ'] * 6 + ['CRA 79 # 10 D 95 APTO 204', 'JUAN PEREZ'] + ['1020304050'] * 4
    filas = app._filas_top(app.contar_ciudad_residencia([{'ciudad_residencia': c} for c in ciudades])['ciudades'], 12, 'Otras')
    assert [f['nombre'] for f in filas] == ['Bogotá D.C.', 'Otras']
    assert sum(f['porcentaje'] for f in filas) == pytest.approx(100)
    assert S._clave_cargo('1020304050') == '' and S._clave_cargo('Agents') == 'AGENTE'


def test_hijos_sin_respuesta_no_es_cero(app):
    assert app.contar_hijos([{}, {'hijos': 0}])['grupos']['sinHijos']['cantidad'] == 1


# ------------------------------------------------------------ que nadie se pueda deducir

def test_celda():
    assert S.celda(0, 20) == 0 and S.celda(10, 20) == 50
    assert [S.celda(c, n) for c, n in ((1, 20), (2, 20), (19, 20), (18, 20), (20, 20), (3, 4))] == [None] * 6
    assert S.celda(20, 20, todos=True) == 100


def test_particion_une_las_filas_pequenas():
    assert [f['nombre'] for f in S.particion([('A', 15), ('B', 1), ('C', 4)], 20)] == ['A', 'Otras categorías']
    assert [f['nombre'] for f in S.particion([('A', 14), ('B', 1), ('C', 2), ('D', 3)], 20)] == ['A', 'D', 'Otras categorías']
    assert sum(f['porcentaje'] for f in S.particion([('A', 15), ('B', 1), ('C', 4)], 20)) == 100


def un_caso_entre_25():
    hs = [historia(i, cargo='AGENTE' if i < 20 else 'CONDUCTOR', mdDx1='TRASTORNO DEPRESIVO F321' if i == 24 else '') for i in range(25)]
    fs = [form(i, ruido_jaqueca='SI' if i == 24 else 'NO', enfermedades_laborales='SI' if i == 24 else 'NO', hormigueos='NO',
               problemas_sueno='NO') for i in range(25)]
    aud = [{'orden_id': f'o{i}', 'diagnostico_od': 'HIPOACUSIA SEVERA' if i == 24 else 'NORMAL', 'diagnostico_oi': 'NORMAL'} for i in range(25)]
    return hs, fs, aud


def test_un_solo_enfermo_no_se_puede_ubicar():
    r = S.construir_informe(armar(*un_caso_entre_25()))
    assert r['evento_laboral'] is None
    for c in r['por_cargo']:
        assert all(c[k] is None for k in ('sintoma_ruido', 'dx_osteo', 'audio')), c
    assert next(p for p in r['pruebas'] if p['nombre'] == 'Audiometría')['filas'] == []
    texto = repr(r['sve']) + repr(r['sintomas']) + repr(r['diagnosticos']) + repr(r['analisis'])
    for palabra in ('mental', 'Auditivo', 'ruido', 'DEPRES', '96', '4,0'):
        assert palabra not in texto, palabra


def test_un_solo_diagnostico_osteomuscular_no_se_puede_ubicar():
    hs = [historia(i, cargo='AGENTE' if i < 20 else 'CONDUCTOR', mdDx1='LUMBAGO NO ESPECIFICADO M545' if i == 24 else '') for i in range(25)]
    assert all(c['dx_osteo'] is None for c in S.construir_informe(armar(hs))['por_cargo'])


def test_no_se_deduce_restando_del_total():
    # 40 agentes con 10 casos, 30 cajeros con 5 y 10 conductores con 1
    hs, i = [], 0
    for cargo, n, casos in (('AGENTE', 40, 10), ('CAJERO', 30, 5), ('CONDUCTOR', 10, 1)):
        for k in range(n):
            hs.append(historia(i, cargo=cargo, mdDx1='LUMBAGO NO ESPECIFICADO M545' if k < casos else '')); i += 1
    dx = {c['cargo']: c['dx_osteo'] for c in S.construir_informe(armar(hs))['por_cargo']}
    assert dx['Conductor'] is None and dx['Cajero'] is None and dx['Agente'] == 25


def test_no_preguntar_no_es_un_no():
    # 10 con formulario simple (sin preguntas de salud) y 10 completos, 6 con dolor
    fs = [{'wix_id': f'o{i}', 'dolor_espalda': ''} if i < 10 else form(i, dolor_espalda='SI' if i < 16 else 'NO', enfermedades_laborales='NO') for i in range(20)]
    r = S.construir_informe(armar([historia(i) for i in range(20)], fs))
    assert r['sintomas'][0]['porcentaje'] == 60 and any('50,0 %' in x for x in r['limitaciones'])
    r = S.construir_informe(armar([historia(i) for i in range(20)], fs[:10]))
    assert 'No se preguntó' in r['evento_texto'] and r['sintomas'] == [] and any('no se hizo' in x for x in r['limitaciones'])


def test_dx_normal_y_examen():
    dx = lambda t: S.diagnosticos_de({'mdDx1': t})
    assert dx('VISION NORMAL') == dx('AUDICIÓN NORMAL') == dx('NORMAL') == dx('Z00.0 EXAMEN MEDICO GENERAL') == []
    assert dx('AUMENTO ANORMAL DE PESO R635') and dx('HIPOACUSIA DERECHA, OIDO IZQUIERDO NORMAL')
    assert dx('Z00.0 EXAMEN MEDICO GENERAL H52.1 MIOPIA') == ['H52.1 MIOPIA']
    assert dx('MIOPIA H521 EXAMEN GENERAL Z000') == ['MIOPIA H521']
    assert dx('MIOPIA Z010') == dx('MIOPIA, Z01.0') == ['MIOPIA'] and dx('EXAMEN Z000 LUMBALGIA') == ['LUMBALGIA']
    assert dx('HIPERTENSION CON EXAMEN NORMAL') and dx('EXAMEN DE OJOS Y DE LA VISION Z010') == []


def test_agudos():
    a = {f'aereo_{o}_{f}': 10 for o in ('od', 'oi') for f in (500, 1000, 2000, 3000, 4000, 6000)}
    assert S.caida_agudos(a) == 'conservado' and S.caida_agudos({}) is None
    assert S.caida_agudos({**a, 'aereo_oi_4000': 70}) == 'elevado'


def test_nombra_a_alguien():
    hs = [{'primerNombre': 'María José', 'primerApellido': 'Pérez'}]
    assert S.nombra_a_alguien('El caso de Maria Jose Perez', hs) and S.nombra_a_alguien('PÉREZ MARÍA', hs)
    assert S.nombra_a_alguien('cc 1.020.304.050', [])
    hs = [{'primerNombre': 'LUZ', 'primerApellido': 'DE LA CRUZ', 'numeroId': '654321'}, {'primerNombre': 'JUAN', 'segundoNombre': 'CARLOS',
          'primerApellido': 'PEREZ', 'segundoApellido': 'GOMEZ'}]
    for bien in ('Resolución 1843 de 2025: 45,5 % con dolor, 12 pausas', 'Vigencia 2025-2026', '500 1000 2000 Hz', '80 000 a 100 000',
                 'fuentes de luz y calidad de la luz'):
        assert not S.nombra_a_alguien(bien, hs), bien
    for mal in ('Carlos Pérez', 'Juan Gómez', 'Luz de la Cruz', 'doc 654.321', 'cel 300 123 4567'):
        assert S.nombra_a_alguien(mal, hs), mal


def _texto_pdf(r):
    from pypdf import PdfReader
    return ' '.join(' '.join(p.extract_text() for p in PdfReader(io.BytesIO(r.data)).pages).split())


def test_pdf_de_una_persona_no_la_describe(app, con_datos, monkeypatch):
    monkeypatch.setattr(app.informe_datos, 'traer', lambda *a: {**con_datos, 'historias': con_datos['historias'][:1], 'audios': [],
                        'formularios': [{**form(0), 'estado_civil': 'VIUDO', 'nivel_educativo': 'POSTGRADO', 'estrato': 6, 'ciudad_residencia': 'CALI'}]})
    r = cliente(app).post('/api/generar-pdf-informe', json=PERIODO)
    texto = _texto_pdf(r)
    assert r.status_code == 200 and 'menos de 5 trabajadores' in texto
    for x in ('Viudo', 'Postgrado', 'Estrato', 'Femenino', 'Cali', '100,0'):
        assert x not in texto, x


@pytest.mark.parametrize('campo', ['analisisMedico', 'exposicionEmpresa', 'recomendacionesIA'])
def test_el_pdf_rechaza_nombres_escritos(app, con_datos, campo):
    # letras: el nombre de prueba termina en número
    con_datos['historias'][0].update(primerNombre='CAMILA', primerApellido='ROJAS')
    texto = 'Seguir el caso de Camila Rojas'
    r = cliente(app).post('/api/generar-pdf-informe', json={**PERIODO, campo: {'edad': texto} if campo == 'recomendacionesIA' else texto})
    assert r.status_code == 400 and 'nombre' in r.json['error']


@pytest.mark.parametrize('cuenta,ok', [
    ({'rol': 'empleado', 'estado': 'aprobado', 'empresas_excluidas': ['otra']}, True), ({'rol': 'empleado', 'estado': 'aprobado', 'empresas_excluidas': ['x']}, False),
    ({'rol': 'admin', 'estado': 'suspendido'}, False), ({'rol': 'admin', 'estado': 'aprobado', 'solo_revisar': True}, False),
    ({'rol': 'admin', 'estado': 'aprobado', 'cuota_ordenes': {'desde': '2026-01-01'}}, False), ({}, False)])
def test_restricciones_de_la_cuenta(app, con_datos, monkeypatch, cuenta, ok):
    monkeypatch.setattr(app.informe_datos, 'cuenta', lambda i: cuenta)
    monkeypatch.setattr(app, 'openai_client', object())
    c = cliente(app)
    assert c.get('/api/informe-condiciones-salud', query_string=PERIODO).status_code == (200 if ok else 403)
    if not ok:
        assert c.post('/api/generar-pdf-informe', json=PERIODO).status_code == 403
        assert c.post('/api/informe-recomendaciones-ia', json={**PERIODO, 'tipos': ['edad']}).status_code == 403


def test_a_la_ia_no_le_llega_texto_de_una_persona(app, con_datos, monkeypatch):
    for i, f in enumerate(con_datos['formularios']):
        f['ciudad_residencia'] = 'CALLE 5 # 10-20' if i == 0 else 'CALI'
    pedidos = []
    monkeypatch.setattr(app, 'openai_client', object())
    monkeypatch.setattr(app, 'call_openai', lambda p, *a: pedidos.append(p) or {'success': True, 'content': 'Pausas activas.'})
    c = cliente(app)
    tipos = c.get('/api/informe-condiciones-salud', query_string=PERIODO).json['tiposIA']
    assert {'genero', 'estrato', 'hogar', 'antecedentes', 'exposicion', 'riesgosCargo', 'sintomas', 'audiometria', 'diagnosticos', 'sve'} <= set(tipos)
    for i in range(0, len(tipos), app.MAX_TIPOS_IA):
        tanda = tipos[i:i + app.MAX_TIPOS_IA]
        r = c.post('/api/informe-recomendaciones-ia', json={**PERIODO, 'tipos': tanda, 'datos': [{'nombre': 'INYECTADO', 'porcentaje': 1}]})
        assert r.status_code == 200 and set(r.json['recomendaciones']) == set(tanda) and r.json['fallidas'] == []
    assert len(pedidos) == len(tipos)
    for malo in (None, [], ['edad'] * 7, 'edad', [1]):
        assert c.post('/api/informe-recomendaciones-ia', json={**PERIODO, 'tipos': malo}).status_code == 400
    assert c.post('/api/informe-recomendaciones-ia', json={**PERIODO, 'tipos': ['inventado']}).json['recomendaciones'] == {}
    assert 'CALLE' not in ''.join(pedidos) and 'INYECTADO' not in ''.join(pedidos) and 'Cali' in ''.join(pedidos)


def test_las_rutas_viejas_con_encuestas_piden_entrar(app, monkeypatch):
    c = app.app.test_client()
    assert c.get('/api/formularios').status_code == 401
    assert c.post('/api/actualizar-formulario', json={'id': 1}).status_code == 401
    assert c.get('/explore-postgres').status_code == 302 and c.get('/ver-formularios.html').status_code == 302
    for cuenta in ({'rol': 'empleado', 'estado': 'aprobado'}, {'rol': 'admin', 'estado': 'suspendido'}, {'rol': 'admin', 'estado': 'aprobado', 'cuota_ordenes': {'por_mes': 5}}):
        monkeypatch.setattr(app.informe_datos, 'cuenta', lambda i, c=cuenta: c)
        assert cliente(app).get('/api/formularios').status_code == 403


def test_salir_del_chat_no_cierra_el_informe(app):
    c = cliente(app)
    ruta = next(str(r) for r in app.app.url_map.iter_rules() if r.endpoint.endswith('twilio_logout'))
    assert c.post(ruta).status_code == 200 and c.get('/informes.html').status_code == 200


def test_el_imc_genera_recomendacion_aunque_no_haya_diagnostico():
    hs = [historia(i, peso='95' if i < 8 else '65', talla='170') for i in range(20)]
    r = S.construir_informe(armar(hs))
    assert any('40,0 %' in x['motivo'] and 'masa corporal' in x['motivo'] for x in r['recomendaciones'])


def _se_deduce(pares, col, todos=False):
    """Ataque: con el total y los cargos publicados, ¿todos los repartos posibles señalan a alguien en un cargo oculto?"""
    ocultos = [n for (c, n), v in zip(pares, col) if v is None and n]
    suma = sum(c for (c, n), v in zip(pares, col) if v is None)
    if len(ocultos) == len([1 for _, n in pares if n]):
        return False  # toda la columna oculta: solo se conoce el total
    for i, n in enumerate(ocultos):
        otros = sum(ocultos) - n
        menor, mayor = max(0, suma - otros), min(n, suma)
        if (menor >= 1 and mayor <= 2) or (menor >= max(1, n - 2) and (not todos or n < S.MINIMO_GRUPO)):
            return True
    return False


@pytest.mark.parametrize('todos', [False, True])
def test_restar_del_total_no_revela_a_nadie(todos):
    import random
    azar = random.Random(7)
    for _ in range(20000):
        pares = []
        for _ in range(azar.randint(1, 6)):
            n = azar.choice([0, 3, 4, 5, 5, 6, 8, 10, 20, 40])
            pares.append((azar.choice([0, 1, 2, n, max(0, n - 1), azar.randint(0, n)]) if n else 0, n))
        pares = [(min(c, n), n) for c, n in pares]
        col = S.columna_publicable(pares, todos)
        assert not _se_deduce(pares, col, todos), (pares, col)
        for (c, n), v in zip(pares, col):
            assert v is None or (n >= 5 and c >= 3 and (todos or n - c >= 3))


def test_dos_cargos_con_todos_enfermos():
    col = S.columna_publicable([(5, 20), (5, 5), (5, 5)])
    assert col == [None, None, None]


def test_lo_que_tienen_todos_no_se_llama_poco_frecuente():
    r = S.construir_informe(armar([historia(i, mdDx1='LUMBALGIA M545') for i in range(18)], [form(i, dolor_espalda='SI') for i in range(18)]))
    texto = repr(r)
    for x in ('poco frecuente', 'Sin hallazgos', 'frecuencia suficiente', 'No se registraron diagnósticos'):
        assert x not in texto, x
    assert any(x['motivo'] == 'Hay cifras reservadas' for x in r['recomendaciones'])


def test_no_senala_el_cargo_equivocado():
    fs = [form(i, dolor_espalda='SI' if i < 25 or 25 <= i < 35 or 50 <= i < 53 else 'NO') for i in range(75)]
    hs = [historia(i, cargo='CONDUCTOR' if i < 25 else 'AGENTE' if i < 50 else 'COCINERO') for i in range(75)]
    assert not any('concentran' in a or 'similar' in a for a in S.construir_informe(armar(hs, fs))['analisis'])


def test_sin_superlativos_si_hay_cifras_reservadas():
    hs = [historia(i, mdDx1='LUMBALGIA M545', mdDx2='ASMA J459' if i < 6 else '') for i in range(18)]
    r = S.construir_informe(armar(hs, [form(i, dolor_espalda='SI', problemas_sueno='SI' if i < 6 else 'NO', enfermedades_laborales='SI') for i in range(18)]))
    texto = ' '.join(r['analisis'])
    assert 'Lo que más' not in texto and 'más frecuente' not in texto and 'con cifra publicable' in texto
    assert any(x['motivo'] == 'Hay cifras reservadas' for x in r['recomendaciones']) and 'pocos casos' not in r['evento_texto']


@pytest.mark.parametrize('dx', ['EXAMEN DE PESQUISA ESPECIAL PARA DIABETES MELLITUS Z131', 'EXAMEN DE PESQUISA ESPECIAL PARA HIPERTENSION Z136',
                                'TAMIZAJE PARA DIABETES Z13.1'])
def test_buscar_una_enfermedad_no_es_tenerla(dx):
    assert S.diagnosticos_de({'mdDx1': dx}) == []


def test_editar_un_formulario_que_no_es_de_bsl(app, monkeypatch):
    import psycopg2
    monkeypatch.setenv('POSTGRES_PASSWORD', 'x')
    monkeypatch.setattr(app.informe_datos, 'cuenta', lambda i: {'rol': 'admin', 'estado': 'aprobado'})
    consultas = []
    cur = type('C', (), {'rowcount': 0, 'execute': lambda s, q, v=None: consultas.append(q), 'close': lambda s: None})()
    monkeypatch.setattr(psycopg2, 'connect', lambda **k: type('N', (), {'cursor': lambda s: cur, 'commit': lambda s: None, 'close': lambda s: None})())
    monkeypatch.setattr(app.requests, 'post', lambda *a, **k: pytest.fail('no debía sincronizar'))
    assert cliente(app).post('/api/actualizar-formulario', json={'id': 1, 'wix_id': 'a', 'cargo': 'X'}).status_code == 404
    assert "tenant_id = 'bsl'" in consultas[0]


# ---------------------------------------------------------------- estrato estimado y mapa de residencia

def _con_lugar(n, **por_persona):
    """n personas; por_persona[campo] es una función del índice."""
    return S.preparar_personas([historia(i) for i in range(n)],
                               [form(i, **{c: f(i) for c, f in por_persona.items()}) for i in range(n)], [], [], [], [])


def test_el_estrato_que_respondio_manda_sobre_el_estimado():
    r = S.construir_informe(_con_lugar(20, estrato=lambda i: 2 if i < 10 else None, estrato_deducido=lambda i: 5))
    assert {f['nombre']: f['porcentaje'] for f in r['estrato']} == {'Estrato 2': 50, 'Estrato 5': 50}
    assert r['estrato_nota'].startswith('Lo que respondió') and any('estimación' in x for x in r['limitaciones'])
    solo = S.construir_informe(_con_lugar(20, estrato_deducido=lambda i: 3))
    assert solo['estrato_nota'].startswith('Estimado') and solo['hay_estrato']
    dicho = S.construir_informe(_con_lugar(20, estrato=lambda i: '3', estrato_deducido=lambda i: 5))
    assert dicho['estrato_nota'] == '' and not any('estimación' in x for x in dicho['limitaciones'])


def test_el_mapa_no_delata_zonas_con_una_o_dos_personas():
    donde = ['SUBA'] * 20 + ['KENNEDY'] * 8 + ['BOSA'] * 2 + ['USME']
    r = S.construir_informe(_con_lugar(31, zona_ciudad=lambda i: 'BOGOTA', localidad=lambda i: donde[i]))
    m = r['mapas'][0]
    assert [f['nombre'] for f in m['filas']] == ['1. Suba', '2. Kennedy', 'Otras localidades']
    z = {x['nombre']: x for x in m['zonas']}
    # Bosa (2) y Usme (1) salen idénticas a Usaquén (nadie)
    for n in ('Bosa', 'Usme'):
        assert {k: z[n][k] for k in ('porcentaje', 'tono', 'puesto')} == {k: z['Usaquén'][k] for k in ('porcentaje', 'tono', 'puesto')}
    assert z['Suba']['tono'] == 5 and round(sum(f['porcentaje'] for f in m['filas'])) == 100


def test_una_sola_persona_en_una_zona_arrastra_a_la_siguiente():
    donde = ['SUBA'] * 20 + ['KENNEDY'] * 8 + ['USME']
    m = S.construir_informe(_con_lugar(29, zona_ciudad=lambda i: 'BOGOTA', localidad=lambda i: donde[i]))['mapas'][0]
    assert [f['nombre'] for f in m['filas']] == ['1. Suba', 'Otras localidades']


def test_sin_suficientes_ubicados_no_hay_mapa():
    assert S.construir_informe(_con_lugar(100, zona_ciudad=lambda i: 'BOGOTA' if i < 19 else None, localidad=lambda i: 'SUBA'))['mapas'] == []
    assert S.construir_informe(_con_lugar(30, zona_ciudad=lambda i: 'CIUDAD_NUEVA', localidad=lambda i: 'X'))['mapas'] == []
    assert S.construir_informe(_con_lugar(4))['mapas'] == []


# Mismo reparto en otra ciudad: con pocas zonas, «Otras» y los blancos del mapa dejaban saber que en una vivían 1 o 2
@pytest.mark.parametrize('ciudad,reparto', [('SOACHA', [15, 10, 7, 5, 2, 1]), ('SANTA_MARTA', [17, 2, 1]), ('SOACHA', [3, 3, 3, 2, 1, 8]), ('BOGOTA', [20, 8, 2, 1])])
def test_el_mapa_no_deja_deducir_zonas_en_blanco(ciudad, reparto):
    S.mapas_de_residencia([])
    zonas = [z['id'] for z in S._ZONAS[ciudad]['zonas'] if z['id']]
    donde = [z for z, n in zip(zonas, reparto) for _ in range(n)]
    mapas = S.construir_informe(_con_lugar(len(donde), zona_ciudad=lambda i: ciudad, localidad=lambda i: donde[i]))['mapas']
    for m in mapas:
        visibles = sum(1 for z in S._ZONAS[ciudad]['zonas'] if any(f['nombre'].split('. ', 1)[-1].startswith(z['nombre'] or '¬') for f in m['filas']))
        blancos = len(S._ZONAS[ciudad]['zonas']) - visibles
        otras = round(sum(f['porcentaje'] for f in m['filas'] if f.get('sinDato')) * len(donde) / 100)
        assert otras == 0 or not 2 * blancos - 1 <= otras <= 2 * blancos
        assert sum(f['porcentaje'] for f in m['filas']) == pytest.approx(100)


# ------------------------------------------------------------ pruebas psicológicas

def scl(i, **altas):
    return {'orden_id': f'o{i}', 'interpretacion': {**{d: 'BAJO' for d, _ in S.SCL90}, **altas}}


def adc(i, mal=False, **k):
    """Todo a favor (o todo en contra) en ansiedad y depresión."""
    from adc_scoring import ANSIEDAD_ITEMS, CONGRUENCIA_ITEMS, DEPRESION_ITEMS
    fila = {'orden_id': f'o{i}', 'cod_empresa': 'X'}
    for items in (*ANSIEDAD_ITEMS.values(), *DEPRESION_ITEMS.values()):
        fila.update({p: 'De acuerdo' if (d == 'DA') == mal else 'En desacuerdo' for p, d in items})
    for items in CONGRUENCIA_ITEMS.values():
        fila.update({p: 'De acuerdo' if d == 'DA' else 'En desacuerdo' for p, d in items})
    return {**fila, **k}


def _psico(n, scl90=(), pruebas=()):
    return S.construir_informe(S.preparar_personas([historia(i) for i in range(n)], [form(i) for i in range(n)], [], [], [], [], scl90, pruebas))


def test_psicologicas():
    r = _psico(40, [scl(i, SOM='ALTO' if i < 8 else 'MEDIO', DEP='ALTO' if i < 2 else 'BAJO') for i in range(40)], [adc(i, i < 10) for i in range(40)])
    p = {x['id']: x for x in r['psicologicas']}
    assert list(p) == ['ansiedad', 'depresion', 'congruencia', 'scl90']
    assert [f for f in p['ansiedad']['filas'] if f['nombre'] == 'Puntaje alto'][0]['porcentaje'] == 25
    assert p['depresion']['filas'][-1] == {'nombre': 'Puntaje alto', 'porcentaje': 25}
    # Depresión del SCL-90 la tienen 2: no se nombra
    assert p['scl90']['filas'] == [{'nombre': 'Somatización (malestar físico)', 'porcentaje': 20}, {'nombre': 'Otras dimensiones', 'porcentaje': None}]
    assert any('valoración por psicología' in x for x in r['analisis']) and any('psicología' in x['texto'] for x in r['recomendaciones'])
    texto = repr(r).lower()
    assert 'no apto' not in texto and 'apto' not in texto.replace('adaptado', '')


def test_psicologicas_solo_si_se_hicieron_y_sin_senalar_a_nadie():
    assert _psico(40)['psicologicas'] == [] and _psico(40, [scl(i) for i in range(4)], [adc(i) for i in range(4)])['psicologicas'] == []
    uno = _psico(40, [scl(i, PSIC='ALTO' if i == 0 else 'BAJO') for i in range(40)], [adc(i, i == 0) for i in range(40)])
    p = {x['id']: x for x in uno['psicologicas']}
    nadie = _psico(40, [scl(i) for i in range(40)], [adc(i) for i in range(40)])
    # Que lo tenga una persona se publica idéntico a que no lo tenga nadie
    assert uno['psicologicas'] == nadie['psicologicas'] and uno['recomendaciones'] == nadie['recomendaciones'] and uno['analisis'] == nadie['analisis']
    assert p['ansiedad']['filas'] == [] and p['depresion']['filas'] == [] and 'Psicoticismo' not in repr(uno)
    assert not any('psicológicas' in x for x in uno['analisis'])
    assert _psico(40, [scl(i) for i in range(40)])['psicologicas'][0]['filas'] == []


def test_adc_mismos_cortes_del_certificado_y_sin_contestar():
    assert S.perfil_adc(adc(0))['ansiedad'] == 'baja' and S.perfil_adc(adc(0, True))['depresion'] == 'alta'
    assert S.perfil_adc({'orden_id': 'o1'}) is None
    from adc_scoring import ANSIEDAD_ITEMS
    media = adc(0, **{p: 'De acuerdo' if d == 'DA' else 'En desacuerdo' for items in list(ANSIEDAD_ITEMS.values())[:2] for p, d in items})
    from adc_scoring import calcular_perfil_adc
    puntaje = calcular_perfil_adc(media)['ansiedad']['general']['estandarizado']
    assert 13 < puntaje <= 17  # en ese tramo SITEL tiene otro corte
    assert S.perfil_adc(media)['ansiedad'] == 'alta' and S.perfil_adc({**media, 'cod_empresa': 'SITEL'})['ansiedad'] == 'normal'
    assert S.perfil_scl90({'interpretacion': '{"SOM": "ALTO"}'}) is None and S.perfil_scl90({'interpretacion': None}) is None
    assert S.perfil_scl90({**scl(0), 'sin_responder': 10}) is None and S.perfil_scl90({**scl(0), 'sin_responder': 2})


def test_congruencia_ocupacional_usa_toda_la_escala():
    from adc_scoring import CONGRUENCIA_ITEMS, calcular_perfil_adc
    puntos = ['En desacuerdo', 'Medianamente en desacuerdo', 'Medianamente de acuerdo', 'De acuerdo']

    def area(a, b):  # a y b: puntos de los dos ítems de conducta ocupacional (cooc39 puntúa al revés)
        return calcular_perfil_adc(adc(0, cooc39=puntos[3 - a], cooc40=puntos[b]))['congruencia']['areas']['Ocupacional']
    assert [area(min(3, c), max(0, c - 3))['conducta']['raw'] for c in range(7)] == [0, 2, 3, 5, 6, 8, 9]  # igual que la plataforma
    assert area(3, 3)['congruencia'] == 'MUY ALTO' and area(0, 0)['congruencia'] == 'MUY BAJO' and area(1, 0)['congruencia'] == 'MUY BAJO'
    assert 'cooc37' not in repr(CONGRUENCIA_ITEMS)
    # Sin contestar no es «muy alto»: no se califica, y esa persona no entra en la congruencia del informe
    for vacio in ({'cooc39': None}, {'cooc39': '', 'cooc40': None}, {'coov32': None}):
        assert calcular_perfil_adc(adc(0, **vacio))['congruencia']['areas']['Ocupacional'] == {
            'congruencia': 'SIN CALIFICAR', **{x: {'raw': '—', 'estandarizado': '—', 'nivel': 'SIN CALIFICAR', 'interpretacion': ''} for x in ('valoracion', 'conducta')}}
        assert 'congruencia' not in S.perfil_adc(adc(0, **vacio)) and set(S.perfil_adc(adc(0))['congruencia']) == {a for a, _ in S.AREAS_CONGRUENCIA}


def test_la_tabla_por_cargo_no_dice_cuantos_tienen_algun_diagnostico(app):
    # Restando se sabría cuántos no tienen diagnóstico
    filas = S.construir_informe(armar([historia(i) for i in range(20)]))['por_cargo']
    assert filas and all(set(f) == {'cargo', 'comparable', 'poblacion', 'riesgos', 'sintoma_osteo', 'sintoma_ruido', 'sintoma_sueno', 'dx_osteo', 'audio', 'visual'} for f in filas)
    raiz = os.path.dirname(app.__file__)
    for archivo in ('static/informes.html', 'templates/informe_pdf.html', 'informe_salud.py'):
        assert 'algún diagnóstico' not in open(os.path.join(raiz, archivo), encoding='utf-8').read().lower(), archivo


def test_cada_grafico_lleva_su_recomendacion_en_el_pdf(app, con_datos):
    con_datos.update(scl90=[scl(i, SOM='ALTO' if i < 8 else 'BAJO') for i in range(20)], adc=[adc(i, i < 5, **({p: 'En desacuerdo' for p in ('cofv01', 'cofv02', 'cofv03')} if i < 6 else {})) for i in range(20)])
    tipos = cliente(app).get('/api/informe-condiciones-salud', query_string=PERIODO).json['tiposIA']
    assert {'scl90', 'ansiedad', 'depresion', 'congruencia'} <= set(tipos)
    marcas = {t: f'MARCA{chr(65 + i // 26)}{chr(65 + i % 26)}Z' for i, t in enumerate(tipos)}
    texto = _texto_pdf(cliente(app).post('/api/generar-pdf-informe', json={**PERIODO, 'recomendacionesIA': {**marcas, 'inventado': 'NOSALE'}}))
    for t, m in marcas.items():
        assert texto.count(m) == 1, t
    assert 'NOSALE' not in texto and 'Marco legal' in texto and 'Resolución 2764 de 2022' in texto and 'Decreto 1072 de 2015' in texto


def test_nunca_dice_que_alguien_no_tiene_diagnostico(app, con_datos):
    pagina = open(os.path.join(os.path.dirname(app.__file__), 'static', 'informes.html'), encoding='utf-8').read()
    r = cliente(app).get('/api/informe-condiciones-salud', query_string=PERIODO)
    for texto in (_texto_pdf(cliente(app).post('/api/generar-pdf-informe', json=PERIODO)), r.get_data(as_text=True), pagina):
        assert 'no tiene un diagn' not in texto and 'sin_diagnostico' not in texto and 'No se registraron diagn' not in texto


def test_congruencia_baja_en_todos_no_se_publica():
    nada = {p: 'De acuerdo' if d == 'DE' else 'En desacuerdo' for k in ('familia', 'relacion', 'autocuidado')
            for p, d in __import__('adc_scoring').CONGRUENCIA_ITEMS[f'{k}_conducta']}
    p = _psico(5, (), [adc(i, **nada) for i in range(5)])['psicologicas']
    assert next(x for x in p if x['id'] == 'congruencia')['filas'] == []


@pytest.mark.parametrize('texto,mal', [('El 77 % no tiene un diagnóstico registrado.', True), ('Hay trabajadores sin diagnóstico.', True),
                                       ('Seguir a los trabajadores con diagnóstico osteomuscular.', False),
    ('La mayoría está sana.', True), ('El resto no presenta enfermedades.', True), ('El 60 % está libre de diagnósticos.', True),
    ('Estos resultados no constituyen un diagnóstico.', False), ('El puntaje alto no equivale a un diagnóstico, por lo que conviene ofrecer apoyo.', False),
    ('Informar sin divulgar los diagnósticos individuales.', False), ('No sobrecargar turnos\nPromover el diagnóstico temprano', False),
    ('Promover hábitos sanos y alimentación sana.', False), ('No reemplaza la valoración. Revisar los diagnósticos.', False)])
def test_la_ia_no_niega_diagnosticos(texto, mal):
    assert S.niega_diagnosticos(texto) is mal


# ---------------------------------------------------------------- secciones traídas del panel de empresas

@pytest.mark.parametrize('texto,grupo', [
    ('APTO PARA EL CARGO SIN RESTRICCIONES MÉDICO-LABORALES.', 'sin'), ('APTO', 'sin'), ('APTO CON RECOMENDACIONES', 'con'),
    ('APTO PARA EL CARGO CON RESTRICCIONES MÉDICO-LABORALES TEMPORALES.', 'con'), ('NO APTO', 'incompatible'),
    ('PRESENTA RESTRICCIONES MÉDICO-LABORALES ACTUALMENTE INCOMPATIBLES CON LAS EXIGENCIAS DEL CARGO EVALUADO.', 'incompatible'),
    ('CONCEPTO PENDIENTE POR VALORACIÓN MÉDICA COMPLEMENTARIA.', 'aplazado'), ('NO PRESENTA DETERIORO FÍSICO POR ACTIVIDAD LABORAL', 'deterioro'), ('PRESENTA DETERIORO', 'otro'),
    ('REINTEGRO SATISFACTORIO CON RECOMENDACIONES', 'con'), ('NO ES APTO', 'incompatible'), ('APLAZADA', 'aplazado'),
    ('APTO SIN RESTRICCIONES NI RECOMENDACIONES', 'sin'), ('APTO SIN RECOMENDACIONES Y RESTRICCIONES', 'sin'), ('APTO, NO TIENE RESTRICCIONES', 'sin'),
    ('APTO SIN NINGUNA RESTRICCION', 'sin'), ('APTO SIN RESTRICCIONES Y RECOMENDACIONES DE HIGIENE POSTURAL', 'con'), ('APTO SIN RESTRICCIONES, CON RECOMENDACIONES', 'con'), ('APTO PARA EL CARGO RECOMENDACIONES MÉDICO-LABORALES.', 'con'), ('', None), (None, None)])
def test_grupo_concepto(texto, grupo):
    assert S.grupo_concepto(texto) == grupo


@pytest.mark.parametrize('texto,tipo', [
    ('PRE INGRESO', 'Ingreso'), ('EXAMEN DE INGRESO', 'Ingreso'), ('POST - INCAPACIDAD', 'Posincapacidad'), ('INGRESO TRABAJO EN ALTURAS', 'Ingreso'), ('PERIÓDICO', 'Periódico'), ('PERIDODICO', 'Periódico'), ('RETIRO', 'Egreso'),
    ('POST-INCAPACIDAD', 'Posincapacidad'), ('POST INCAPACIDAD', 'Posincapacidad'), ('POSINCAPACIDAD', 'Posincapacidad'),
    ('SEGUMIENTO', 'Seguimiento y recomendaciones'), ('REUBICACION', 'Seguimiento y recomendaciones'), ('', 'Otros exámenes'), ('VIDEOCONSULTA', 'Otros exámenes')])
def test_tipo_examen(texto, tipo):
    assert S.tipo_examen(texto) == tipo


def test_evaluaciones_y_asistencia():
    hs = [historia(i, tipoExamen='PERIÓDICO', atendido='ATENDIDO' if i < 15 else 'PENDIENTE') for i in range(20)]
    hs += [historia(100 + i, tipoExamen='PERIODICO', atendido='PENDIENTE', fechaAtencion='2026-06-01') for i in range(9)]  # aún no les toca
    hs.append(historia(0, _id='otra', tipoExamen='PERIODICO', atendido='PENDIENTE'))  # la misma persona, reprogramada
    hs += [historia(200 + i, tipoExamen='INGRESO') for i in range(5)] + [historia(300 + i, tipoExamen='POST-INCAPACIDAD') for i in range(2)]
    filas = S.evaluaciones(hs, hoy='2026-06-01')
    # Posincapacidad (2 personas) no se nombra
    assert [f['nombre'] for f in filas] == ['Periódico', 'Ingreso', 'Otros exámenes'] and filas[0]['asistencia'] == 75
    assert sum(f['porcentaje'] for f in filas) == pytest.approx(100)
    assert S.evaluaciones([]) == []


def test_por_vigilar_no_depende_de_los_diagnosticos():
    def refieren(n, si, dx, **k):
        hs = [historia(i, mdDx1='HIPOACUSIA H919' if i < dx else '') for i in range(n)]
        return S.construir_informe(armar(hs, [form(i, ruido_jaqueca='SI' if i < si else 'NO', fuma='SI' if i < 10 else 'NO', **k) for i in range(n)]))['por_vigilar']
    assert refieren(40, 20, 0) == refieren(40, 20, 1) == refieren(40, 20, 20)
    assert [(f['nombre'], f['porcentaje']) for f in refieren(40, 20, 8)] == [('Auditivo', 50), ('Respiratorio', 25), ('Otros sistemas', None)]
    assert all(f['id'] != 'auditivo' for f in refieren(40, 40, 3) + refieren(40, 39, 9) + refieren(40, 2, 0))


def test_por_vigilar_no_delata_una_pregunta_reservada():
    # Con 0, 2, 39 o 40 casos de dolor de espalda sale lo mismo: ni la suma ni la ausencia dicen cuál fue
    def vigilar(espalda):
        fs = [form(i, dolor_espalda='SI' if i < espalda else 'NO', hormigueos='SI' if i < 5 else 'NO', fuma='SI' if i < 10 else 'NO',
                   enfermedad_pulmonar='SI' if i < 4 else 'NO') for i in range(40)]
        return [(f['nombre'], f['porcentaje']) for f in S.construir_informe(armar([historia(i) for i in range(40)], fs))['por_vigilar']]
    assert vigilar(0) == vigilar(2) == vigilar(39) == vigilar(40) == [('Respiratorio', 25), ('Otros sistemas', None)]


@pytest.mark.parametrize('dx', ['TRASTORNO DE LA DIGESTACION', 'TUMOR BENIGNO LIPOMATOSO D179', 'HIPOACUSIA H903'])
def test_no_oculta_lo_que_no_es_sensible(dx):
    assert not S._DX_SENSIBLE.search(S.plano(dx))


@pytest.mark.parametrize('comunes', [0, 8])
def test_sin_mas_diagnosticos_no_se_distingue_de_uno_o_dos(comunes):
    def informe(raros):
        dx = lambda i: 'LUMBAGO M545' if i < comunes else 'ASMA J459' if i < comunes + raros else ''
        r = S.construir_informe(armar([historia(i, mdDx1=dx(i)) for i in range(20)]))
        return r['diagnosticos'], r['sve'], r['analisis'], r['recomendaciones']
    assert informe(0) == informe(1) == informe(2) and informe(0)[0][-1]['porcentaje'] is None and informe(0)[1][-1]['porcentaje'] is None


def test_ninguno_no_se_distingue_de_uno_o_dos():
    def familiares(infartos):
        fs = [form(i, familia_hipertension='SI' if i < 9 else 'NO', familia_diabetes='SI' if i < 8 else 'NO', familia_cancer='SI' if i < 7 else 'NO',
                   familia_infartos='SI' if i < infartos else 'NO') for i in range(20)]
        return S.construir_informe(armar([historia(i) for i in range(20)], fs))['familiares']
    assert familiares(0) == familiares(1) == familiares(2) and familiares(0)[-1]['porcentaje'] is None


@pytest.mark.parametrize('dx', ['EMBARAZO CONFIRMADO Z321', 'EMBARAZO DE ALTO RIESGO', 'HIPERTENSION GESTACIONAL O13X', 'ENFERMEDAD POR VIH B24X',
                                'INFECCION ASINTOMATICA POR VIH Z21X', 'TUMOR MALIGNO DE LA MAMA C509', 'CÁNCER DE TIROIDES',
                                'NEOPLASIA MALIGNA DE MAMA', 'CA DE MAMA', 'ENFERMEDAD DE HODGKIN', 'PACIENTE SEROPOSITIVO', 'V.I.H.', 'PREECLAMPSIA'])
def test_diagnosticos_que_no_se_nombran_al_empleador(dx):
    r = S.construir_informe(armar([historia(i, mdDx1=dx if i < 8 else 'LUMBAGO M545' if i < 14 else '') for i in range(20)]))
    assert [f['porcentaje'] for f in r['diagnosticos']] == [30, None] and r['diagnosticos'][1]['nombre'] == 'Otros diagnósticos'
    assert not re.search('embaraz|gestac|vih|malign|cáncer', repr({k: v for k, v in r.items() if k != 'familiares'}).lower())


def test_conceptos_no_arrastran_al_mayoritario():
    hs = [historia(i, mdConceptoFinal='APTO' if i < 38 else 'APTO CON RECOMENDACIONES') for i in range(40)]
    assert S.construir_informe(armar(hs))['conceptos'] == [{'nombre': 'Apto sin restricciones', 'porcentaje': 95}, {'nombre': 'Otros conceptos', 'porcentaje': 5}]


def test_el_no_de_relleno_de_wix_no_es_respuesta():
    wix = dict(dolor_espalda='Sí', hormigueos='No', dolor_cabeza='No', problemas_sueno='No', presion_alta='No', fuma='No', hernias='No')
    hs = [historia(i) for i in range(20)]
    fs = [{'wix_id': f'o{i}', **wix} if i < 10 else form(i, presion_alta='SI' if i < 15 else 'NO') for i in range(20)]
    r = S.construir_informe(armar(hs, fs))
    assert next(f for f in r['condiciones'] if f['nombre'] == 'Presión arterial alta')['porcentaje'] == 50


def test_habitos_y_familiares():
    fs = [form(i, ejercicio='+ de 2 días semanales' if i < 10 else 'Ocasionalmente', consumo_licor='Nunca', familia_diabetes='SI' if i < 5 else 'NO',
               familia_geneticas='SI', familia_infecciosas='SI', diagnostico_cancer='SI' if i < 6 else 'NO', embarazo='SI' if i < 6 else 'NO') for i in range(20)]
    r = S.construir_informe(armar([historia(i) for i in range(20)], fs))
    assert [h['id'] for h in r['habitos']] == ['ejercicio']  # todos respondieron «Nunca» al licor: no se publica
    assert r['habitos'][0]['filas'] == [{'nombre': 'Ocasionalmente', 'porcentaje': 50}, {'nombre': '2 o más días a la semana', 'porcentaje': 50}]
    assert r['familiares'] == [{'nombre': 'Diabetes', 'porcentaje': 25}]  # las otras no se preguntaron
    assert not re.search('embaraz|genétic|infeccios|cáncer', repr(r).lower())


def test_secciones_nuevas_en_el_pdf(app, con_datos):
    for i, h in enumerate(con_datos['historias']):
        h.update(tipoExamen='PERIÓDICO', mdConceptoFinal='APTO CON RECOMENDACIONES' if i < 6 else 'APTO')
    for i, f in enumerate(con_datos['formularios']):
        f.update(ejercicio='Ocasionalmente' if i < 9 else '1 día semanal', familia_diabetes='SI' if i < 9 else 'NO')
    texto = _texto_pdf(cliente(app).post('/api/generar-pdf-informe', json=PERIODO))
    for t in ('Evaluaciones y conceptos médicos', 'Asistencia', 'Apto con recomendaciones o restricciones', 'Antecedentes familiares', 'Actividad física'):
        assert t in texto, t


# ---------------------------------------------------------------- análisis de cada gráfico

def test_toda_norma_citada_esta_en_el_marco_legal():
    import informe_analisis as A
    marco = ' '.join(f'{n} {t}' for g in S.TEORIA['marcoLegal'] for n, t in g['normas'])
    usadas = {n for f in A._F.values() for n in f[3]}
    assert usadas == set(A.NORMAS)  # ninguna sobra ni falta
    for norma, _ in A.NORMAS.values():
        assert re.split(r', | \(', norma)[0] in marco, norma
    # Derogadas o que ya no obligan: verificado el 30-dic-2026
    citado = repr(A._F) + repr(A.NORMAS)
    for vieja in ('2346', '1075 de 1992', '1792', '40150', '1857 de 2017', '652 de 2012'):
        assert vieja not in citado, vieja


def test_cada_grafico_del_pdf_tiene_analisis(app, con_datos):
    import informe_analisis as A
    datos, personas, estadisticas, r = app._calcular_informe('X', '2026-01-01', '2026-12-30')
    dist = app.construir_distribuciones_pdf(estadisticas)
    f = A.fichas(dist, r)
    assert set(S.graficos(dist, r)) <= set(f)
    assert all(x['riesgos'] and x['normas'] and x['acciones'] and x['escena'].startswith('<svg') for x in f.values())
    texto = _texto_pdf(cliente(app).post('/api/generar-pdf-informe', json=PERIODO))
    assert texto.count('Qué dice la norma') == texto.count('Qué hacer') > 10
    assert 'Alcance y limitaciones' not in texto and 'Resumen' not in texto


@pytest.mark.parametrize('oculta', ['Otras categorías', 'Con alteración (agrupado)', 'Otras frecuencias'])
def test_no_suma_si_algo_quedo_agrupado(oculta):
    import informe_analisis as A
    assert A.suma([{'nombre': 'Sobrepeso', 'porcentaje': 20}, {'nombre': oculta, 'porcentaje': 5}], ('Sobrepeso', 'Obesidad')) is None
    assert A.suma([{'nombre': 'Sobrepeso', 'porcentaje': 20}, {'nombre': 'Obesidad', 'porcentaje': 5}], ('Sobrepeso', 'Obesidad')) == 25


def test_la_lectura_solo_repite_cifras_publicadas():
    import informe_analisis as A
    r = {'por_cargo': [{'comparable': True, 'cargo': 'A', 'sintoma_osteo': 40, 'sintoma_ruido': None, 'sintoma_sueno': 10},
                       {'comparable': True, 'cargo': 'B', 'sintoma_osteo': 20, 'sintoma_ruido': 9, 'sintoma_sueno': 12}], 'mapas': []}
    texto = A.leer('sintomasCargo', [], r)[0]
    assert '«A» (40,0 %)' in texto and 'ruido' not in texto and 'sueño' not in texto  # falta una cifra; diferencia pequeña
    # Con algo reservado no hay superlativos
    filas = [{'nombre': 'Dolor de espalda', 'porcentaje': 30}, {'nombre': 'Otros síntomas', 'porcentaje': None}]
    assert A.leer('sintomas', filas, r)[0] == 'Entre lo que tiene cifra publicable está dolor de espalda (30,0 %).'
    assert A.leer('audiometria', [{'nombre': 'Audición normal', 'porcentaje': 100}], r) == ('', None, '')  # no dice que todos estén bien
    # La asistencia más baja se busca en toda la tabla, también en «Otros exámenes» y en lo que nadie se hizo
    ex = lambda n, p, a: {'nombre': n, 'porcentaje': p, 'asistencia': a}
    assert 'la de egreso: 0,0 %' in A.leer('evaluaciones', [ex('Ingreso', 90, 95), ex('Egreso', 0, 0), ex('Otros exámenes', 10, 20)], r)[0]
    assert 'la de otros exámenes: 20,0 %' in A.leer('evaluaciones', [ex('Ingreso', 90, 95), ex('Otros exámenes', 10, 20)], r)[0]
    # Que lo hagan todos no se afirma; lo unido en «Otras…» de un dato que no es de salud se dice como mínimo
    f = lambda n, p, **k: {'nombre': n, 'porcentaje': p, **k}
    assert A.leer('licor', [f('1 día a la semana', 60), f('2 o más días a la semana', 40)], r)[1] is None
    assert 'El 45,0 % de los evaluados, como mínimo, tiene hijos' in A.leer('hijos', [f('Sin hijos', 50), f('1 hijo', 45), f('Otras categorías', 5)], r)[0]
    assert A.leer('estrato', [f('Estrato 2', 15), f('No reporta', 85, sinDato=True)], r)[1] is None
    assert A._y(['cáncer', 'infartos']) == 'cáncer e infartos' and A._y(['a', 'hierro']) == 'a y hierro'
    assert A.leer('scl90', [{'nombre': 'Depresión', 'porcentaje': 20}], r)[1] is None


def test_las_lecturas_no_niegan_diagnosticos():
    import informe_analisis as A
    for escena, contexto, riesgos, normas, acciones in A._F.values():
        for t in (contexto, *riesgos, *acciones, *(A.NORMAS[n][1] for n in normas)):
            assert not S.niega_diagnosticos(t), t
