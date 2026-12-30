"""
Reglas del informe de condiciones de salud (Resolución 1843 de 2025, art. 20). Módulo puro: no toca
la base ni la red; recibe filas y devuelve porcentajes y textos.

El art. 20 exige: a) sociodemográficos (sexo, edad, composición familiar, estrato); b) antecedentes de
exposición; c) exposición actual por área, proceso u oficio; d) sintomatología; e) resultados generales
de pruebas; f) diagnósticos; g) análisis; h) recomendaciones derivadas del análisis. Y prohíbe los datos
personales o individualizados. Toda cifra que sale de aquí pasa por una de estas reglas:
- `celda`: un porcentaje de salud no se publica si lo tienen 1 o 2 personas, si solo 1 o 2 NO lo tienen o si
  lo tienen todas (en un cargo se sabría la salud de cada uno).
- `particion`: en las tablas que suman 100 %, las filas de 1 o 2 personas se unen.
- `columna_publicable`: en las tablas por cargo se comprueba qué se deduce restando los cargos publicados del total,
  y se ocultan los que hagan falta para que no se sepa la salud de un cargo entero ni dónde hay 1 o 2 casos.
- Los cargos de menos de MINIMO_GRUPO personas van juntos y con menos de MINIMO_GRUPO evaluados no hay tablas.

Si un dato no se recogió, el informe lo dice. Nunca se rellena con un supuesto.
"""
import re
import unicodedata

MINIMO_GRUPO = 5   # personas: por debajo no se publica el detalle de salud de un grupo
MINIMO_CASOS = 3   # personas: por debajo una condición va en «Otros»
MINIMO_COMPARAR = 20  # personas: por debajo, el análisis no compara el cargo con otros
MAX_CARGOS = 12
PREVALENCIA_RELEVANTE = 5  # %: desde aquí un sistema genera recomendación

# Los ids son los que guarda el formulario del trabajador (columnas riesgos_actuales / riesgos_anteriores)
FACTORES_RIESGO = [
    ('biomecanico', 'Biomecánico', 'posturas prolongadas, movimientos repetitivos, carga'),
    ('psicosocial', 'Psicosocial', 'carga mental, turnos, atención al público'),
    ('fisico', 'Físico', 'ruido, iluminación, temperaturas, vibración, radiación'),
    ('quimico', 'Químico', 'polvos, gases, vapores, líquidos'),
    ('biologico', 'Biológico', 'virus, bacterias, hongos, fluidos'),
    ('seguridad', 'Condiciones de seguridad', 'alturas, máquinas, electricidad, tránsito, orden público'),
]
IDS_RIESGO = {f[0] for f in FACTORES_RIESGO}

SINTOMAS = [
    ('dolor_cabeza', 'Dolor de cabeza frecuente'),
    ('dolor_espalda', 'Dolor de espalda'),
    ('hormigueos', 'Hormigueos musculares'),
    ('ruido_jaqueca', 'Molestia o jaqueca por ruido'),
    ('problemas_sueno', 'Problemas de sueño'),
]
# El embarazo se deja fuera a propósito: no aporta al diagnóstico y puede usarse para discriminar (art. 21)
ANTECEDENTES = [
    ('enfermedad_osteomuscular', 'Enfermedad o lesión osteomuscular diagnosticada'),
    ('presion_alta', 'Presión arterial alta'),
    ('problemas_azucar', 'Problemas de azúcar'),
    ('problemas_cardiacos', 'Problemas cardíacos'),
    ('enfermedad_pulmonar', 'Enfermedad pulmonar'),
    ('enfermedad_higado', 'Enfermedad del hígado'),
    ('hernias', 'Hernias'),
    ('varices', 'Várices'),
    ('hepatitis', 'Hepatitis'),
    ('condicion_medica', 'Condición médica en tratamiento'),
    ('cirugia_ocular', 'Cirugía ocular'),
    ('cirugia_programada', 'Cirugía programada'),
    ('usa_anteojos', 'Usa anteojos'),
    ('usa_lentes_contacto', 'Usa lentes de contacto'),
    ('fuma', 'Fuma'),
]

# Sistemas de vigilancia. Mismos criterios de BSL-PLATAFORMA2 (src/helpers/vigilancia-sistemas.js):
# por código CIE-10 o por el nombre, porque en la base conviven textos con y sin código.
SISTEMAS = [
    ('osteomuscular', 'Osteomuscular', re.compile(
        r'\bM ?\d{2}|\bG ?56|MANGUITO|TUNEL CARPIANO|QUERVAIN|SINOVITIS|TENDINITIS|EPICONDILITIS|BURSITIS|'
        r'HERNIA DISCAL|DISCO (CERVICAL|LUMBAR)|LUMBALGIA|LUMBAGO|CERVICALGIA|DORSALGIA|MIALGIA|GONALGIA|'
        r'ESCOLIOSIS|ESPONDIL|OSTEOMUSCULAR')),
    ('visual', 'Visual', re.compile(
        r'\bH ?[0-5]\d|ASTIGMATISMO|MIOPIA|PRESBICIA|HIPERMETROPIA|AMETROPIA|REFRACCION|AGUDEZA VISUAL|'
        r'CONJUNTIVITIS|\bVISION\b|\bVISUAL')),
    ('auditivo', 'Auditivo', re.compile(
        r'\bH ?(8\d|9[0-5])|HIPOACUSIA|PRESBIACUSIA|PERDIDA AUDITIVA|INDUCIDA POR (EL )?RUIDO|'
        r'EFECTOS DEL RUIDO|ACUSTICO|SORDERA|TINNITUS|ACUFENO|COFOSIS')),
    ('mental', 'Salud mental y sueño', re.compile(
        r'\bF ?(?!17)\d{2}|\bG ?47|\bZ ?73|DEPRESI|ANSIEDAD|BURNOUT|ESTRES|ADAPTATIV|BIPOLAR|'
        r'TRASTORNOS? DEL SUENO|INSOMNIO')),
    ('cardiovascular', 'Cardiovascular y metabólico', re.compile(
        r'\bI ?\d{2}|\bE ?(0[0-7]|1[0-4]|78)|HIPERTENSION(?! (INTRA)?OCULAR)|ARRITMIA|CARDIAC|DIABETES|'
        r'TIROID|DISLIPIDEMIA|HIPERCOLESTEROL')),
    ('respiratorio', 'Respiratorio', re.compile(
        r'\bJ ?[3-9]\d|ASMA|EPOC|BRONQUITIS(?! AGUDA)|ENFERMEDAD PULMONAR|NEUMOCONIOSIS|RINITIS (ALERGICA|CRONICA)')),
    ('piel', 'Dermatológico', re.compile(r'\bL ?\d{2}|DERMATITIS|URTICARIA|PSORIASIS')),
    ('peso', 'Sobrepeso y obesidad', re.compile(
        r'SOBREPESO|OBESIDAD|AUMENTO ANORMAL DE PESO|\bE ?66|\bR ?63\.?5')),
]
NOMBRE_SISTEMA = {s[0]: s[1] for s in SISTEMAS}

# Un «examen de salud», un «adulto sano» o un «visión normal» no es un diagnóstico
_Z_EXAMEN = re.compile(r'\bZ ?(0\d|1[0-3])\.?\d{0,2}\b')
_OTRO_CODIGO = re.compile(r'\b[A-Y] ?\d{2}\.?\d{0,2}\b')
_NO_ES_DX = re.compile(r'ADULTO SANO|PACIENTE SANO|^SANO$|SIN HALLAZGOS|^NINGUN|^NO APLICA')
_NORMAL = re.compile(r'\bNORMAL(ES)?\b')
_ENFERMEDAD = re.compile(r'(ITIS|OSIS|OPIA|ISMO|ALGIA|ACUSIA|PATIA|EMIA|OMETROPIA|SINDROME|TRASTORNO|HIPERTENSION|DIABETES|SOBREPESO|OBESIDAD|\bASMA|'
                         r'LUMBAGO|HERNIA|MIGRANA|DEPRESION|ANSIEDAD|INSOMNIO|TUNEL CARPIANO|VARICES|GASTRITIS)\b')
_EXAMEN = re.compile(r'\bEXAMEN(ES)?\b( (DE|DEL|LA|LOS|Y|MEDICOS?|GENERAL|PREEMPLEO|SALUD|INGRESO|EGRESO|PERIODICO|OCUPACIONAL|OJOS|OIDOS|VISION|AUDICION)\b)*')

RECOMENDACIONES = {
    'osteomuscular': 'Incluir los cargos con mayor sintomatología en el sistema de vigilancia osteomuscular: inspección '
                     'ergonómica del puesto (o del sitio de trabajo en casa), pausas activas dirigidas a espalda y miembros '
                     'superiores y control médico de los casos con diagnóstico.',
    'visual': 'Asegurar la corrección óptica de quienes presentan alteración sin corregir, revisar iluminación, reflejos y '
              'distancia de las pantallas, y programar control visual en el examen periódico.',
    'auditivo': 'Confirmar con audiometría clínica los tamizajes alterados, medir el ruido en los puestos expuestos (incluido '
                'el uso de diadema) y vincular los casos confirmados al programa de conservación auditiva.',
    'mental': 'Contrastar estos hallazgos con la batería de riesgo psicosocial (Resolución 2764 de 2022), revisar turnos y carga '
              'de trabajo y difundir una ruta confidencial de atención en salud mental.',
    'cardiovascular': 'Implementar un programa de riesgo cardiovascular con toma de tensión, control de perfil lipídico y glicemia '
                      'y remisión a la EPS de los casos sin tratamiento.',
    'respiratorio': 'Verificar la exposición a polvos, vapores o sensibilizantes en los cargos afectados, definir la necesidad de '
                    'espirometría y reforzar el programa contra el tabaquismo.',
    'piel': 'Identificar el contacto con sustancias irritantes o sensibilizantes y revisar los guantes y la protección de la piel.',
    'peso': 'Desarrollar un programa de alimentación saludable y actividad física durante la jornada, con seguimiento del índice '
            'de masa corporal en el examen periódico.',
}


def plano(valor):
    """Mayúsculas, sin tildes y con un solo espacio."""
    t = unicodedata.normalize('NFKD', str(valor if valor is not None else ''))
    t = ''.join(c for c in t if not unicodedata.combining(c))
    return ' '.join(t.upper().split())


def es_si(valor):
    return plano(valor) in ('SI', 'S', 'TRUE', '1', 'YES', 'Y')


def pct(parte, total):
    return parte / total * 100 if total else 0


def fmt(valor):
    """12.34 -> '12,3 %'"""
    if 0 < valor < 0.1:
        return 'menos del 0,1 %'
    return f'{valor:.1f} %'.replace('.', ',')


def celda(casos, total, todos=False):
    """% publicable de un dato de salud en un grupo, o None si dejaría ver la salud de alguien. `todos` permite el
    100 % (exposición: que todos los conductores señalen el tránsito describe el cargo, no a la persona)."""
    if total < MINIMO_GRUPO or 0 < casos < MINIMO_CASOS:
        return None
    if casos == total:
        return 100 if todos else None
    if 0 < total - casos < MINIMO_CASOS:
        return None
    return pct(casos, total)


def particion(conteos, total, otros='Otras categorías'):
    """Filas de una tabla cuyas categorías suman el 100 %. Las de 1 o 2 personas se unen; si juntas siguen siendo
    1 o 2, se les suma la siguiente más pequeña."""
    filas = [[n, c] for n, c in conteos if c]
    juntar = [f for f in filas if f[1] < MINIMO_CASOS]
    if juntar:
        quedan = sorted((f for f in filas if f[1] >= MINIMO_CASOS), key=lambda f: f[1])
        if sum(f[1] for f in juntar) < MINIMO_CASOS and quedan:
            juntar.append(quedan[0])
        filas = [f for f in filas if f not in juntar] + [[otros, sum(f[1] for f in juntar)]]
    return [{'nombre': n, 'porcentaje': pct(c, total)} for n, c in filas]


_CONECTORES = {'DE', 'DEL', 'LA', 'LAS', 'LOS', 'Y', 'EL', 'SAN'}


def nombra_a_alguien(texto, historias):
    """El trozo de un texto (escrito a mano o por la IA) que nombra a un evaluado o parece un documento o un celular; o None."""
    texto = str(texto or '')
    m = re.search(r'\d{7,}|\b\d{1,3}(?:\.\d{3}){2,}\b|\b3\d{2}[ .-]\d{3}[ .-]?\d{2}[ .-]?\d{2}\b|\S+@\S+\.\w+', texto)
    if m:
        return m.group()
    documentos = {d for d in (re.sub(r'\D', '', str(h.get('numeroId') or '')) for h in historias) if len(d) >= 6}
    for m in re.finditer(r'\d[\d.\s-]{4,}\d', texto):
        if re.sub(r'\D', '', m.group()) in documentos:
            return m.group()

    def partes(h, *campos):
        return {x for c in campos for x in plano(h.get(c)).split() if len(x) > 2 and x not in _CONECTORES}
    palabras = [x for x in re.findall(r'[A-Z]+', plano(texto)) if x not in _CONECTORES]
    pares = {(a, b) for i, a in enumerate(palabras) for b in palabras[i + 1:i + 4]}
    presentes = set(palabras)
    for h in historias:
        nombres = partes(h, 'primerNombre', 'segundoNombre') & presentes
        for n in nombres:
            for a in partes(h, 'primerApellido', 'segundoApellido') & presentes:
                if a != n and ((n, a) in pares or (a, n) in pares):
                    return f'{n} {a}'.title()
    return None


def texto_publicable(texto, cantidad):
    """Si un texto que escribió el trabajador puede salir en el PDF: lo puso un mínimo de personas y no parece
    un documento, un teléfono o una dirección."""
    return cantidad >= MINIMO_CASOS and not re.search(r'#|@|\d{3}', str(texto))


# ---------------------------------------------------------------- personas

def una_por_persona(historias):
    """Atenciones terminadas, una por documento: la más reciente. Sin documento, cuenta sola."""
    vistas, salida = set(), []
    ordenadas = sorted(historias, key=lambda h: str(h.get('fechaAtencion') or ''), reverse=True)
    for h in ordenadas:
        if plano(h.get('atendido')) != 'ATENDIDO':
            continue
        doc = re.sub(r'[^A-Z0-9]', '', plano(h.get('numeroId')))
        clave = doc or f"_{h.get('_id')}"
        if clave in vistas:
            continue
        vistas.add(clave)
        salida.append(h)
    return salida


def _sin_examen(texto):
    """Quita de un diagnóstico la parte del código Z00–Z13 (examen); si no hay otro código, no queda nada."""
    z = _Z_EXAMEN.search(texto)
    if not z:
        return texto
    otro = _OTRO_CODIGO.search(texto)
    # «Examen de pesquisa para diabetes Z131» dice qué se buscó, no qué se encontró
    if not otro and re.search(r'PESQUISA|TAMIZAJE|EXAMEN(ES)? .*\bPARA\b|HISTORIA|ANTECEDENTE|CONTACTO CON|OBSERVACION POR', plano(texto)):
        return ''
    if not otro:  # «MIOPIA Z010» conserva la miopía; «EXAMEN DE PREEMPLEO Z021» no deja nada
        resto = ' '.join(_EXAMEN.sub(' ', _Z_EXAMEN.sub(' ', texto)).split())
        return resto if _ENFERMEDAD.search(plano(resto)) else ''
    if otro.start() < z.start():
        return texto[:otro.end()] if texto[:otro.start()].strip() else texto[:z.start()]
    return texto[otro.start():] if not texto[:z.start()].strip() else texto[z.end():]


def diagnosticos_de(historia):
    """Diagnósticos de mdDx1 y mdDx2, sin repetir y sin los que no son enfermedad (Z00–Z13, «adulto sano»)."""
    salida, vistos = [], set()
    for campo in ('mdDx1', 'mdDx2'):
        # La coma separa diagnósticos, salvo cuando introduce el código: «OBESIDAD CONSTITUCIONAL, E66.8»
        for parte in re.split(r'[;\n]|,(?!\s*[A-Z]\d{2})', str(historia.get(campo) or '')):
            nombre = _sin_examen(' '.join(parte.split()).upper()).strip(' .,-')
            clave = plano(nombre)
            if not clave or clave in vistos or _NO_ES_DX.search(clave):
                continue
            if _NORMAL.search(clave) and not _ENFERMEDAD.search(clave) and not _OTRO_CODIGO.search(clave):
                continue
            vistos.add(clave)
            salida.append(nombre)
    return salida


def sistemas_de(dx):
    """Ids de los sistemas a los que pertenece un diagnóstico."""
    t = plano(dx)
    return [sid for sid, _, patron in SISTEMAS if patron.search(t)]


def riesgos_de(valor):
    """'fisico,quimico' -> {'fisico','quimico'}; 'ninguno' -> set(); sin respuesta -> None."""
    if valor is None:
        return None
    partes = valor if isinstance(valor, (list, tuple)) else str(valor).split(',')
    partes = {str(p).strip().lower() for p in partes if str(p).strip()}
    if not partes:
        return None
    conocidos = partes & IDS_RIESGO
    if conocidos:
        return conocidos
    return set() if 'ninguno' in partes else None


# ---------------------------------------------------------------- pruebas

SIN_ALTERACION = {'normal', 'conservado'}

def _numero(valor):
    m = re.search(r'\d+(?:[.,]\d+)?', str(valor if valor is not None else ''))
    return float(m.group().replace(',', '.')) if m else None


def clasificar_audiometria(a):
    """'normal' | 'leve' | 'moderada' | None, por el peor oído. Con diagnóstico escrito manda el diagnóstico;
    sin él, el promedio de 500, 1000, 2000 y 3000 Hz (hasta 25 dB es normal)."""
    textos = [plano(a.get('diagnostico_od')), plano(a.get('diagnostico_oi'))]
    niveles = []
    for t in textos:
        if not t:
            continue
        if re.search(r'MODERAD|SEVER|GRAVE|PROFUND|COFOSIS', t):
            niveles.append(2)
        elif 'LEVE' in t or 'HIPOACUSIA' in t:
            niveles.append(1)
        elif 'NORMAL' in t:
            niveles.append(0)
    if not niveles:
        for oido in ('od', 'oi'):
            v = [a.get(f'aereo_{oido}_{f}') for f in (500, 1000, 2000, 3000)]
            v = [x for x in v if x is not None]
            if len(v) >= 3:
                promedio = sum(v) / len(v)
                niveles.append(0 if promedio <= 25 else 1 if promedio <= 40 else 2)
    return ('normal', 'leve', 'moderada')[max(niveles)] if niveles else None


def caida_agudos(a):
    """'conservado' | 'elevado' | None: umbral de 4000 y 6000 Hz, donde suele empezar el daño por ruido. Es una
    descripción del trazado (más de 25 dB en algún oído), no un diagnóstico."""
    v = [a.get(f'aereo_{o}_{f}') for o in ('od', 'oi') for f in (4000, 6000)]
    v = [x for x in v if x is not None]
    return ('elevado' if max(v) > 25 else 'conservado') if len(v) >= 2 else None


def clasificar_visual(v):
    """'normal' | 'corregida' | 'alterada' | None. Sirve para la visiometría y para el tamizaje virtual."""
    t = plano(v.get('diagnostico') or v.get('concepto'))
    if not t:
        return None
    if 'SIN CORRECCION' in t or 'PARCIAL' in t or 'REVISION' in t:
        return 'alterada'
    if 'AMETROPIA CON CORRECCION' in t:
        return 'corregida'
    if 'EMETROPE' in t or 'NORMAL' in t or 'ACEPTABLE' in t:
        return 'normal'
    return None


def clasificar_voz(v):
    t = plano(v.get('concepto'))
    if not t:
        return None
    return 'normal' if 'SIN HALLAZGOS' in t or 'NORMAL' in t else 'alterada'


def imc_de(historia, formulario):
    """IMC con el peso y la talla que midió el médico; si faltan, los que declaró el trabajador."""
    for peso, talla in ((historia.get('peso'), historia.get('talla')),
                        (formulario.get('peso'), formulario.get('estatura'))):
        p, t = _numero(peso), _numero(talla)
        if not p or not t:
            continue
        if t > 3:
            t /= 100
        imc = p / (t * t) if t else 0
        if 12 <= imc <= 70:
            return imc
    return None


def resultados_pruebas(personas):
    """Literal e): por cada prueba, qué parte de los evaluados se la hizo y cómo salió. Solo con MINIMO_GRUPO o más."""
    total = len(personas)
    pruebas = []

    def agregar(nombre, valores, etiquetas, nota=''):
        validos = [v for v in valores if v is not None]
        if len(validos) < MINIMO_GRUPO:
            return
        conteos = [(k, et, sum(1 for v in validos if v == k)) for k, et in etiquetas]
        alterados = sum(c for k, _, c in conteos if k not in SIN_ALTERACION)
        # Si solo 1 o 2 están alterados, si solo 1 o 2 no lo están o si lo están todos, la tabla los señalaría
        if alterados and celda(alterados, len(validos)) is None:
            filas = []
        else:
            sanos = [(et, c) for k, et, c in conteos if k in SIN_ALTERACION]
            filas = particion(sanos, len(validos), 'Sin alteración') if alterados else [
                {'nombre': et, 'porcentaje': pct(c, len(validos))} for et, c in sanos if c]
            filas += particion([(et, c) for k, et, c in conteos if k not in SIN_ALTERACION], len(validos), 'Con alteración (agrupado)')
        pruebas.append({'nombre': nombre, 'cobertura': pct(len(validos), total), 'nota': nota, 'filas': filas})

    agregar('Audiometría', [p['audio'] for p in personas], [
        ('normal', 'Audición normal'), ('leve', 'Disminución leve'), ('moderada', 'Disminución moderada o mayor')],
        'Se clasifica por el oído más comprometido, con el diagnóstico escrito o, sin él, con el promedio de 500 a 3000 Hz. '
        'El tamizaje no reemplaza la audiometría clínica.')
    agregar('Audiometría: frecuencias agudas (4000 y 6000 Hz)', [p['agudos'] for p in personas], [
        ('conservado', 'Hasta 25 dB en los dos oídos'), ('elevado', 'Más de 25 dB en algún oído')],
        'Es donde suele comenzar el daño por ruido. Describe el trazado: no es un diagnóstico ni establece su causa.')
    agregar('Evaluación visual', [p['visual'] for p in personas], [
        ('normal', 'Normal'), ('corregida', 'Alteración con corrección adecuada'),
        ('alterada', 'Alteración sin corregir o que requiere revisión')])
    agregar('Evaluación de la voz', [p['voz'] for p in personas], [
        ('normal', 'Sin hallazgos'), ('alterada', 'Con hallazgos')])

    def rango_imc(v):
        return None if v is None else 'bajo' if v < 18.5 else 'normal' if v < 25 else 'sobrepeso' if v < 30 else 'obesidad'
    agregar('Índice de masa corporal', [rango_imc(p['imc']) for p in personas], [
        ('bajo', 'Bajo peso'), ('normal', 'Normal'), ('sobrepeso', 'Sobrepeso'), ('obesidad', 'Obesidad')],
        'Con el peso y la talla del examen o, si no se midieron, los que declaró el trabajador.')

    for campo, nombre, normal in (
            ('colesterol_total', 'Colesterol total', lambda v: v < 200),
            ('colesterol_ldl', 'Colesterol LDL', lambda v: v < 130),
            ('trigliceridos', 'Triglicéridos', lambda v: v < 150),
            ('glicemia_pre', 'Glicemia en ayunas', lambda v: 70 <= v < 100)):
        valores = []
        for p in personas:
            v = next((n for n in (_numero(l.get(campo)) for l in p['labs']) if n), None)
            valores.append(None if v is None else 'normal' if normal(v) else 'alterada')
        agregar(nombre, valores, [('normal', 'En el rango esperado'), ('alterada', 'Fuera del rango esperado')])
    return pruebas


# ---------------------------------------------------------------- cargos

_MISMO_CARGO = {'AGENT': 'AGENTE', 'AGENTS': 'AGENTE', 'AGENTES': 'AGENTE'}


def _clave_cargo(cargo):
    clave = ' '.join(re.sub(r'[^A-Z0-9 ]', ' ', plano(cargo)).split())
    if re.search(r'\d{3}', clave):
        return ''  # un documento o un teléfono en el campo del cargo
    return _MISMO_CARGO.get(clave, clave)


def agrupar_por_cargo(personas):
    """[(nombre, personas)] de mayor a menor; los cargos de menos de MINIMO_GRUPO van en «Otros cargos». Si ese
    resto tampoco llega al mínimo, se une al cargo más pequeño publicado: así no se deduce por resta."""
    grupos = {}
    for p in personas:
        grupos.setdefault(_clave_cargo(p['cargo']), []).append(p)
    sin_cargo = grupos.pop('', [])
    ordenados = sorted(grupos.items(), key=lambda g: (-len(g[1]), g[0]))
    publicados = [(k.capitalize(), v) for k, v in ordenados if len(v) >= MINIMO_GRUPO][:MAX_CARGOS]
    claves = {k for k, _ in publicados}
    resto = sin_cargo + [p for k, v in ordenados if k.capitalize() not in claves for p in v]
    if resto and len(resto) < MINIMO_GRUPO and publicados:
        nombre, menor = publicados.pop()
        publicados.append((f'{nombre} y otros cargos', menor + resto))
    elif resto:
        publicados.append(('Otros cargos o sin cargo registrado' if publicados else 'Todos los cargos', resto))
    return publicados


def _contesto(form, columna):
    """El formulario simple no hace las preguntas de salud: su respuesta queda vacía, y vacío no es «No»."""
    return bool(plano(form.get(columna)))


def _pct_si(personas, *columnas):
    """% que contestó Sí a alguna de las columnas, sobre quienes las contestaron; None si no se puede publicar."""
    con = [p['form'] for p in personas if any(_contesto(p['form'], c) for c in columnas)]
    return celda(sum(1 for f in con if any(es_si(f.get(c)) for c in columnas)), len(con))


COLUMNAS_CARGO = ('sintoma_osteo', 'sintoma_ruido', 'sintoma_sueno', 'dx', 'dx_osteo', 'audio', 'visual')


def _valores_posibles(ocultos, todos):
    """Para cada cargo oculto [(casos, personas)], el mínimo y el máximo de casos compatibles con la suma, que cualquiera
    obtiene restando del total los cargos publicados. Se calcula con lo que sabría quien conoce estas reglas."""
    suma = sum(c for c, _ in ocultos)
    # Si todos se ocultaron por la regla básica, cada uno tiene 0 a 2 casos o le faltan 0 a 2 para ser todos
    basicos = all(_oculto(c, n, todos) for c, n in ocultos)
    if not basicos:
        personas = sum(n for _, n in ocultos)
        return [(max(0, suma - (personas - n)), min(n, suma)) for _, n in ocultos]
    opciones = [{*range(3), *range(n - 2, n + 1)} if n >= MINIMO_GRUPO else range(n + 1) for _, n in ocultos]
    salida = []
    for i, propias in enumerate(opciones):
        sumas = {0}
        for j, otras in enumerate(opciones):
            if j != i:
                sumas = {s + x for s in sumas for x in otras if s + x <= suma}
        posibles = [x for x in propias if suma - x in sumas]
        salida.append((min(posibles), max(posibles)))
    return salida


def _oculto(casos, total, todos):
    return total < MINIMO_GRUPO or casos < MINIMO_CASOS or (not todos and total - casos < MINIMO_CASOS)


def columna_publicable(pares, todos=False):
    """[(casos, personas)] por cargo -> [% o None]. None es «menos de 3 casos, pocas respuestas o cifra reservada»: el 0
    tampoco se distingue, porque decir dónde no hay casos deja ver dónde sí."""
    ocultos = {i for i, (c, n) in enumerate(pares) if _oculto(c, n, todos)}

    def se_deduce():
        lista = [pares[i] for i in ocultos if pares[i][1]]
        if not lista:
            return False
        casos, personas = sum(c for c, _ in lista), sum(n for _, n in lista)
        if 0 < casos < MINIMO_CASOS or (casos and not todos and personas - casos < MINIMO_CASOS):
            return True
        for (_, n), (menor, mayor) in zip(lista, _valores_posibles(lista, todos)):
            if menor >= 1 and mayor < MINIMO_CASOS:
                return True
            if menor >= max(1, n - 2) and (not todos or n < MINIMO_GRUPO):
                return True
        return False
    while len(ocultos) < len(pares) and se_deduce():
        ocultos.add(min((i for i in range(len(pares)) if i not in ocultos), key=lambda i: pares[i][1]))
    return [None if i in ocultos else pct(c, n) for i, (c, n) in enumerate(pares)]


def exposicion_por_cargo(personas):
    """Literal c): lo que manifiesta el trabajador y los hallazgos objetivos del examen, por cargo u oficio."""
    grupos = agrupar_por_cargo(personas)

    def encuesta(grupo, *columnas):
        con = [p['form'] for p in grupo if any(_contesto(p['form'], c) for c in columnas)]
        return sum(1 for f in con if any(es_si(f.get(c)) for c in columnas)), len(con)

    def prueba(grupo, campo, alterados):
        con = [p[campo] for p in grupo if p[campo] is not None]
        return sum(1 for v in con if v in alterados), len(con)
    contar = {
        'sintoma_osteo': lambda g: encuesta(g, 'dolor_espalda', 'hormigueos'),
        'sintoma_ruido': lambda g: encuesta(g, 'ruido_jaqueca'),
        'sintoma_sueno': lambda g: encuesta(g, 'problemas_sueno'),
        'dx': lambda g: (sum(1 for p in g if p['dx']), len(g)),
        'dx_osteo': lambda g: (sum(1 for p in g if any('osteomuscular' in sistemas_de(d) for d in p['dx'])), len(g)),
        'audio': lambda g: prueba(g, 'audio', ('leve', 'moderada')),
        'visual': lambda g: prueba(g, 'visual', ('alterada',)),
    }
    filas = [{
        'cargo': nombre,
        # Con pocas personas un porcentaje salta por azar: no se compara entre cargos
        'comparable': len(g) >= MINIMO_COMPARAR and not nombre.startswith(('Otros', 'Todos')),
        'poblacion': pct(len(g), len(personas)), 'riesgos': {},
    } for nombre, g in grupos]
    for col in COLUMNAS_CARGO:
        for fila, valor in zip(filas, columna_publicable([contar[col](g) for _, g in grupos])):
            fila[col] = valor
    respuestas = [[p['riesgos'] for p in g if p['riesgos'] is not None] for _, g in grupos]
    for fid, _, _ in FACTORES_RIESGO:
        for fila, valor in zip(filas, columna_publicable([(sum(1 for x in r if fid in x), len(r)) for r in respuestas], todos=True)):
            fila['riesgos'][fid] = valor
    return filas


# ---------------------------------------------------------------- informe

def preparar_personas(historias, formularios, audios, visuales, voces, laboratorios):
    """Una ficha por persona, uniendo todo por el id de la orden."""
    def por_orden(filas, columna='orden_id'):
        indice = {}
        for f in filas:
            indice.setdefault(f.get(columna), []).append(f)
        return indice
    forms, aud, vis = por_orden(formularios, 'wix_id'), por_orden(audios), por_orden(visuales)
    voz, lab = por_orden(voces), por_orden(laboratorios)

    def primero(filas, clasificar):
        return next((c for c in map(clasificar, filas) if c), None)
    personas = []
    for h in una_por_persona(historias):
        oid = h.get('_id')
        form = (forms.get(oid) or [{}])[0]
        personas.append({
            'form': form, 'dx': diagnosticos_de(h),
            'cargo': h.get('cargo') or form.get('empresa1') or form.get('profesion_oficio') or '',
            'riesgos': riesgos_de(form.get('riesgos_actuales')),
            'riesgos_antes': riesgos_de(form.get('riesgos_anteriores')),
            'audio': primero(aud.get(oid, []), clasificar_audiometria),
            'agudos': primero(aud.get(oid, []), caida_agudos),
            'visual': primero(vis.get(oid, []), clasificar_visual),
            'voz': primero(voz.get(oid, []), clasificar_voz),
            'labs': lab.get(oid, []), 'imc': imc_de(h, form),
        })
    return personas


def _publicar_casos(conteos, otros):
    """[(nombre, casos, total)] -> filas de mayor a menor; lo que no se puede publicar va sin cifra en una fila `otros`."""
    filas, ocultos = [], False
    for nombre, casos, total in sorted(conteos, key=lambda x: (-pct(x[1], x[2]), x[0])):
        if not casos:
            continue
        valor = celda(casos, total)
        if valor is None:
            ocultos = True
        else:
            filas.append({'nombre': nombre, 'porcentaje': valor})
    return filas, ocultos and otros


def _reportan(personas, preguntas, otros):
    conteos = []
    for c, et in preguntas:
        con = [p['form'] for p in personas if _contesto(p['form'], c)]
        if len(con) >= MINIMO_GRUPO:
            conteos.append((et, sum(1 for f in con if es_si(f.get(c))), len(con)))
    filas, resto = _publicar_casos(conteos, otros)
    if resto:
        filas.append({'nombre': resto, 'porcentaje': None})
    return filas


def _distribucion(valores, etiquetas, total):
    conteos = [(et, sum(1 for v in valores if v == k)) for k, et in etiquetas]
    falta = total - sum(c for _, c in conteos)
    filas = particion(conteos + [('No reporta', falta)], total)
    for f in filas:
        if f['nombre'] == 'No reporta':
            f['sinDato'] = True
    return filas


def _hogar(form):
    n = _numero(form.get('personas_hogar'))
    return None if n is None else 'solo' if n <= 1 else '2-3' if n <= 3 else '4-5' if n <= 5 else '6+'


def construir_informe(personas):
    """Todo lo que publica el informe además de las distribuciones de siempre. Sin un solo dato individual."""
    total = len(personas)
    detalle = total >= MINIMO_GRUPO
    r = {'detalle': detalle, 'hay_estrato': False, 'hay_hogar': False, 'hay_exposicion': False, 'hay_antecedentes': False}

    if not detalle:
        return {**r, 'estrato': [], 'hogar': [], 'limitaciones': [
            f'Se evaluaron menos de {MINIMO_GRUPO} trabajadores. No se publican sus datos sociodemográficos ni de salud porque '
            'permitirían identificarlos (Resolución 1843 de 2025, art. 20).']}

    estratos = [str(p['form'].get('estrato') or '').strip() for p in personas]
    r['hay_estrato'] = any(e in '123456' and e for e in estratos)
    r['estrato'] = _distribucion(estratos, [(str(i), f'Estrato {i}') for i in range(1, 7)], total) if r['hay_estrato'] else []
    hogares = [_hogar(p['form']) for p in personas]
    r['hay_hogar'] = any(hogares)
    r['hogar'] = _distribucion(hogares, [('solo', 'Vive solo(a)'), ('2-3', '2 a 3 personas'), ('4-5', '4 a 5 personas'),
                                         ('6+', '6 personas o más')], total) if r['hay_hogar'] else []
    # b) antecedentes de exposición
    con_form = [p for p in personas if p['form']]
    preguntados = sum(1 for p in personas if _contesto(p['form'], 'enfermedades_laborales'))
    r['evento_laboral'] = _pct_si(personas, 'enfermedades_laborales')
    r['evento_texto'] = (
        f"El {fmt(r['evento_laboral'])} de quienes respondieron declara haber tenido una enfermedad laboral o un accidente de trabajo."
        if r['evento_laboral'] is not None else
        'La proporción con enfermedad laboral o accidente de trabajo no se publica porque permitiría identificar a las personas.'
        if preguntados >= MINIMO_GRUPO else
        'No se preguntó por enfermedades laborales ni accidentes de trabajo en las evaluaciones de este período.')
    for clave, campo, bandera in (('antecedentes', 'riesgos_antes', 'hay_antecedentes'), ('exposicion', 'riesgos', 'hay_exposicion')):
        resp = [p[campo] for p in personas if p[campo] is not None]
        r[bandera] = len(resp) >= MINIMO_GRUPO
        r[clave] = sorted(
            [{'nombre': f'{n} ({ej})', 'corto': n, 'porcentaje': celda(sum(1 for x in resp if fid in x), len(resp), todos=True)}
             for fid, n, ej in FACTORES_RIESGO], key=lambda f: -1 if f['porcentaje'] is None else -f['porcentaje'] - 1) if r[bandera] else []
        r[f'{clave}_cobertura'] = pct(len(resp), total)

    # c) por oficio, d) síntomas, e) pruebas
    r['por_cargo'] = exposicion_por_cargo(personas)
    r['sintomas'] = _reportan(personas, SINTOMAS, 'Otros síntomas')
    r['condiciones'] = _reportan(personas, ANTECEDENTES, 'Otras condiciones')
    r['pruebas'] = resultados_pruebas(personas)

    # f) diagnósticos
    conteo, nombres = {}, {}
    for p in personas:
        for dx in p['dx']:
            conteo[plano(dx)] = conteo.get(plano(dx), 0) + 1
            nombres.setdefault(plano(dx), dx.capitalize() if not re.search(r'\d', dx) else dx)
    filas, resto = _publicar_casos([(nombres[k], c, total) for k, c in conteo.items()], 'Otros diagnósticos')
    r['diagnosticos'] = filas[:15]
    if len(filas) > 15:
        resto = 'Otros diagnósticos'
    if resto:
        r['diagnosticos'].append({'nombre': resto, 'porcentaje': None})
    con_dx = celda(sum(1 for p in personas if p['dx']), total)
    r['sin_diagnostico'] = None if con_dx is None else 100 - con_dx

    # Vigilancia: diagnóstico del médico o, en visual y auditivo, prueba alterada
    casos = {sid: 0 for sid, _, _ in SISTEMAS}
    for p in personas:
        mios = {s for dx in p['dx'] for s in sistemas_de(dx)}
        if p['audio'] in ('leve', 'moderada'):
            mios.add('auditivo')
        if p['visual'] == 'alterada':
            mios.add('visual')
        for s in mios:
            casos[s] += 1
    # Los sistemas de 1 o 2 personas van juntos y sin nombrarlos: decir «Salud mental: agrupado» ya las señala
    ids = {n: s for s, n in NOMBRE_SISTEMA.items()}
    filas, resto = _publicar_casos([(NOMBRE_SISTEMA[s], c, total) for s, c in casos.items()], 'Otros sistemas')
    r['sve'] = [{'id': ids[f['nombre']], **f} for f in filas] + ([{'id': None, 'nombre': resto, 'porcentaje': None}] if resto else [])

    r['encuesta_cobertura'] = pct(sum(1 for p in con_form if any(_contesto(p['form'], c) for c, _ in SINTOMAS)), total)
    r['limitaciones'] = _limitaciones(r)
    r['analisis'] = _analisis(r)
    r['recomendaciones'] = _recomendaciones(r)
    return r


def _limitaciones(r):
    l = []
    if not r['hay_estrato']:
        l.append('El estrato socioeconómico no se preguntó en las evaluaciones de este período.')
    if not r['hay_hogar']:
        l.append('De la composición familiar se dispone del estado civil y el número de hijos; no se preguntó con cuántas personas vive.')
    if not r['hay_antecedentes']:
        l.append('Los factores de riesgo de trabajos anteriores no se registraron de forma tabulable en este período.')
    if not r['hay_exposicion']:
        l.append('Los factores de riesgo del cargo actual, manifestados por el trabajador, no se registraron de forma tabulable en este período.')
    if r['encuesta_cobertura'] == 0:
        l.append('La encuesta de síntomas y antecedentes de salud no se hizo en las evaluaciones de este período.')
    elif r['encuesta_cobertura'] < 80:
        l.append(f"Solo el {fmt(r['encuesta_cobertura'])} de los evaluados respondió la encuesta de salud; "
                 'la sintomatología se calcula sobre ellos.')
    return l


def _analisis(r):
    """Literal g): lectura de los hallazgos de ESTA población. Cada frase sale de un dato del informe."""
    a = []
    if r['sintomas'] and r['sintomas'][0]['porcentaje'] is not None:
        s = [f for f in r['sintomas'] if f['porcentaje'] is not None][:2]
        # Con una fila sin cifra no hay superlativos: lo reservado puede ser lo que tienen todos
        a.append(('Entre los síntomas con cifra publicable están ' if any(f['porcentaje'] is None for f in r['sintomas'])
                  else 'Lo que más refieren los trabajadores es ') + ' y '.join(f"{f['nombre'].lower()} ({fmt(f['porcentaje'])})" for f in s) + '.')
    # Si falta la cifra de un cargo grande no se compara: podría ser justamente el de más síntomas
    osteo = [c for c in r['por_cargo'] if c['comparable']]
    if len(osteo) > 1 and all(c['sintoma_osteo'] is not None for c in osteo):
        mayor, menor = max(osteo, key=lambda c: c['sintoma_osteo']), min(osteo, key=lambda c: c['sintoma_osteo'])
        if mayor['sintoma_osteo'] - menor['sintoma_osteo'] >= 5:
            a.append(f"Los síntomas osteomusculares se concentran en «{mayor['cargo']}» ({fmt(mayor['sintoma_osteo'])}), frente a "
                     f"«{menor['cargo']}» ({fmt(menor['sintoma_osteo'])}).")
        else:
            a.append('Los síntomas osteomusculares se reparten de forma similar entre los cargos.')
    if r['exposicion']:
        top = r['exposicion'][0]
        if top['porcentaje']:
            a.append(f"El factor de riesgo que más trabajadores identifican en su cargo actual es el {top['corto'].lower()} ({fmt(top['porcentaje'])}).")
    if r['evento_laboral']:
        a.append(f"El {fmt(r['evento_laboral'])} declara haber tenido una enfermedad laboral o un accidente de trabajo.")
    vigilados = [s for s in r['sve'] if s['porcentaje'] is not None]
    if vigilados:
        reservado = any(s['porcentaje'] is None for s in r['sve'])
        a.append(('Por diagnóstico médico o prueba alterada, entre los grupos con cifra publicable están ' if reservado else
                  'Por diagnóstico médico o prueba alterada, el hallazgo más frecuente es del grupo ') +
                 (' y ' if reservado else '; le sigue ').join(f"{s['nombre'].lower()} ({fmt(s['porcentaje'])})" for s in vigilados[:2]) + '.')
    elif r['sve']:
        a.append('Hay diagnósticos o pruebas alteradas cuya frecuencia no se publica porque permitiría identificar a las personas.')
    else:
        a.append('No se registraron diagnósticos ni pruebas alteradas de los sistemas en vigilancia.')
    if r['sin_diagnostico'] is not None:
        a.append(f"El {fmt(r['sin_diagnostico'])} no tiene un diagnóstico registrado en su evaluación. Esto no equivale a ausencia de "
                 'enfermedad: describe lo consignado por el médico.')
    a.append('Estos resultados describen asociaciones en la población evaluada; no establecen el origen laboral de ninguna condición.')
    return a


def _recomendaciones(r):
    """Literal h): solo de los sistemas con peso en esta población, cada una con el dato que la motiva."""
    salida = []
    for s in r['sve']:
        if s['porcentaje'] is not None and s['porcentaje'] >= PREVALENCIA_RELEVANTE:
            salida.append({'motivo': f"{s['nombre']}: {fmt(s['porcentaje'])} de los evaluados", 'texto': RECOMENDACIONES[s['id']]})
    ya = {s['id'] for s in r['sve'] if (s['porcentaje'] or 0) >= PREVALENCIA_RELEVANTE}
    por_sintoma = {f['nombre']: f['porcentaje'] for f in r['sintomas'] if f['porcentaje'] is not None}
    for etiqueta, sistema in (('Dolor de espalda', 'osteomuscular'), ('Problemas de sueño', 'mental'),
                              ('Molestia o jaqueca por ruido', 'auditivo')):
        v = por_sintoma.get(etiqueta, 0)
        if sistema not in ya and v >= PREVALENCIA_RELEVANTE:
            salida.append({'motivo': f'{etiqueta}: lo refiere el {fmt(v)}', 'texto': RECOMENDACIONES[sistema]})
    imc = next((p['filas'] for p in r['pruebas'] if p['nombre'] == 'Índice de masa corporal'), [])
    fuera = sum(f['porcentaje'] for f in imc if f['nombre'] != 'Normal')
    if 'peso' not in ya and fuera >= PREVALENCIA_RELEVANTE:
        salida.append({'motivo': f'Índice de masa corporal fuera del rango normal: {fmt(fuera)} de quienes tienen el dato',
                       'texto': RECOMENDACIONES['peso']})
    if r['exposicion'] and r['exposicion'][0]['porcentaje']:
        e = r['exposicion'][0]
        salida.append({'motivo': f"Riesgo {e['corto'].lower()}: lo manifiesta el {fmt(e['porcentaje'])}",
                       'texto': 'Contrastar esta percepción con la matriz de peligros de la empresa y priorizar los controles en los cargos '
                                'donde más se manifiesta.'})
    reservadas = any(f['porcentaje'] is None for f in r['sintomas'] + r['condiciones'] + r['sve']) or any(not p['filas'] for p in r['pruebas'])
    if reservadas:
        salida.append({'motivo': 'Hay cifras reservadas',
                       'texto': 'Algunos hallazgos no se publican para no identificar a las personas. Definir con el médico de la IPS las '
                                'actividades de prevención y vigilancia que correspondan, y mantener las evaluaciones periódicas.'})
    if not salida:
        salida.append({'motivo': 'Sin hallazgos predominantes',
                       'texto': 'Mantener las evaluaciones periódicas y las actividades de promoción y prevención, y revisar de nuevo '
                                'estos indicadores en el siguiente período.'})
    if not r['hay_exposicion']:
        salida.append({'motivo': 'Exposición sin registrar en este período',
                       'texto': 'Remitir a la IPS la matriz de peligros y los perfiles de cargo (Resolución 1843 de 2025, art. 5, literal d) '
                                'para relacionar los hallazgos con la exposición de cada oficio.'})
    return salida


TEORIA = {
    'marcoGeneral': {
        'titulo': 'Marco General',
        'descripcion': 'BIENESTAR Y SALUD LABORAL S.A.S entrega este diagnóstico general de salud en cumplimiento de los artículos 4 '
                       '(literal g) y 20 de la Resolución 1843 de 2025 del Ministerio del Trabajo. Es insumo para los programas de medicina '
                       'preventiva y del trabajo de la empresa y para su Sistema de Gestión de Seguridad y Salud en el Trabajo (Decreto 1072 de '
                       '2015 y Resolución 0312 de 2019). Se presenta de forma general: no contiene datos personales ni individualizados.'
    },
    'objetivos': [
        {'numero': '01', 'titulo': 'Describir las características sociodemográficas de la población evaluada'},
        {'numero': '02', 'titulo': 'Describir la exposición a factores de riesgo, anterior y actual, por oficio'},
        {'numero': '03', 'titulo': 'Presentar los síntomas, los resultados de las pruebas y los diagnósticos encontrados'},
        {'numero': '04', 'titulo': 'Analizar los hallazgos e identificar los grupos que requieren vigilancia'},
        {'numero': '05', 'titulo': 'Recomendar acciones para mejorar las condiciones de salud y de trabajo'},
    ],
    'metodologia': {
        'titulo': 'Metodología',
        'descripcion': 'Se incluyen los trabajadores con evaluación médica ocupacional terminada en el período; cada uno cuenta una sola vez, '
                       'con su evaluación más reciente. La información proviene de la encuesta que diligencia el trabajador, la evaluación del '
                       'médico y las pruebas complementarias. Para proteger la identidad, las categorías con menos de tres personas y los '
                       'cargos con menos de cinco se unen, y las cifras que permitirían deducir la salud de alguien no se publican.',
        'pruebas': [
            {'nombre': 'Evaluación médica', 'descripcion': 'Identifica alteraciones del estado de salud que puedan relacionarse con el trabajo o agravarse con él.'},
            {'nombre': 'Prueba osteomuscular', 'descripcion': 'Examen postural y osteomuscular de ingreso, periódico o de egreso.'},
            {'nombre': 'Evaluación visual', 'descripcion': 'Mide la capacidad visual y detecta alteraciones que requieren corrección o control.'},
            {'nombre': 'Audiometría', 'descripcion': 'Determina el umbral mínimo de audición. En modalidad de tamizaje, los resultados alterados deben confirmarse.'},
        ]
    },
    'contenidoInforme': [
        'Información sociodemográfica', 'Antecedentes de exposición laboral', 'Exposición laboral actual, por cargo u oficio',
        'Sintomatología reportada', 'Resultados generales de las pruebas', 'Diagnósticos identificados', 'Análisis de los hallazgos',
        'Recomendaciones',
    ],
    'conceptosMedicos': [
        {'concepto': 'Sin recomendaciones laborales', 'color': 'green',
         'descripcion': 'La persona puede desempeñar el cargo sin medidas adicionales.'},
        {'concepto': 'Con recomendaciones laborales', 'color': 'yellow',
         'descripcion': 'Puede desempeñar el cargo atendiendo sugerencias de cuidado, que no limitan sus funciones.'},
        {'concepto': 'Con restricciones laborales', 'color': 'orange',
         'descripcion': 'Hay tareas o condiciones que deben limitarse o adaptarse, con la vigencia que indica el médico.'},
        {'concepto': 'Aplazado', 'color': 'gray',
         'descripcion': 'Falta información o una valoración complementaria para emitir el concepto.'},
    ],
    'sugerenciasGenerales': [],
}
