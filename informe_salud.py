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
import json
import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone

from adc_scoring import ANSIEDAD_ITEMS, DEPRESION_ITEMS, calcular_perfil_adc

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
    ('enfermedad_autoinmune', 'Enfermedad autoinmune diagnosticada'),
    ('trastorno_psicologico', 'Trastorno psicológico o psiquiátrico actual'),
    ('sintomas_psicologicos', 'Antecedente psicológico o psiquiátrico'),
    ('alergias', 'Alergias'),
    ('medicamentos', 'Toma medicamentos'),
]
# Solo lo que orienta prevención. Fuera, por poder usarse para discriminar: genéticas, hereditarias, infecciosas y
# trastornos mentales de la familia (y el cáncer propio, arriba)
FAMILIARES = [('familia_hipertension', 'Hipertensión'), ('familia_diabetes', 'Diabetes'), ('familia_cancer', 'Cáncer'),
              ('familia_infartos', 'Infartos')]
# Preguntas que el formulario de Wix no hacía: su «No» es de relleno (condiciones-salud.js de la plataforma, `soloActual`)
_NO_ESTABAN_EN_WIX = {
    'condicion_medica', 'presion_alta', 'enfermedad_pulmonar', 'enfermedad_higado', 'hepatitis', 'enfermedad_autoinmune',
    'cirugia_programada', 'alergias', 'medicamentos', 'ruido_jaqueca', 'enfermedad_osteomuscular', 'enfermedades_laborales',
    'trastorno_psicologico', 'sintomas_psicologicos', 'fuma'}
# Lo que el trabajador refiere de cada sistema (las preguntas de vigilancia-sistemas.js de la plataforma)
PREGUNTAS_SISTEMA = {
    'osteomuscular': ('dolor_espalda', 'hormigueos', 'enfermedad_osteomuscular'),
    'mental': ('trastorno_psicologico', 'sintomas_psicologicos', 'problemas_sueno'),
    'respiratorio': ('enfermedad_pulmonar', 'fuma'),
    'auditivo': ('ruido_jaqueca',),
    'cardiovascular': ('presion_alta', 'problemas_cardiacos', 'problemas_azucar'),
}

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
# No se nombran ante el empleador aunque los tengan varios: embarazo, VIH (art. 21) y cáncer. Van en «Otros diagnósticos»
_DX_SENSIBLE = re.compile(r'\bO ?\d{2}|\bZ ?(21|3[2-9])|\bB ?2[0-4]|\bC ?\d{2}|\bD ?0\d|\bZ ?(51|85)|EMBARA[ZS]|OBSTETRIC|\b(PRE)?GESTA(NTE|CION)|GRAVID|ECLAMPSIA|PUERPER|\bPOST?PARTO|\bPARTO\b|CESAREA|LACTANCIA|ABORTO|'
                          r'\bV\.? ?I\.? ?H\b|\bHIV\b|\bSIDA\b|INMUNODEFICIENCIA|SEROPOSITIV|RETROVIRUS|CANCER|NEOPLASIA|TUMOR(ES)? \(?MALIGN|METASTASI|HODGKIN|BLASTOMA|SEMINOMA|'
                          r'\bCA\.? (DE )?(MAMA|TIROIDES|PROSTATA|COLON|CERVIX|CUELLO|OVARIO|PIEL|GASTRICO)\b|CARCINOMA|LEUCEMIA|LINFOMA|MELANOMA|SARCOMA|MIELOMA')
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
    if not todos and total - casos < MINIMO_CASOS:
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


_SIN_DX = re.compile(
    r"\bNO (TIENEN?|PRESENTAN?|REGISTRAN?|REPORTAN?|CUENTAN? CON|HAY)\b[^.;:]{0,30}\b(DIAGNOSTICOS?|ENFERMEDAD(ES)?)\b|"
    r"\b(CARECEN?|LIBRES?) DE\b[^.;:]{0,20}\b(DIAGNOSTICOS?|ENFERMEDAD(ES)?)\b|"
    r"\b(TRABAJADOR(ES|AS?)?|PERSONAS?|EMPLEAD[OA]S?|EVALUAD[OA]S?|POBLACION|MAYORIA|QUIENES (ESTAN )?) ?SIN (NINGUN )?(DIAGNOSTICOS?|ENFERMEDAD(ES)?)\b|"
    r"\b(ESTAN?|SON|ES|SE ENCUENTRAN?) (COMPLETAMENTE |MAYORMENTE |EN GENERAL )?SAN[OA]S?\b")


def niega_diagnosticos(texto):
    """La IA no puede afirmar que alguien no tiene diagnósticos o está sano (Daniel, 30-dic-2026: «esto no se puede decir»)."""
    return any(_SIN_DX.search(plano(linea)) for linea in str(texto or '').splitlines())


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

SIN_ALTERACION = {'normal', 'conservado', 'baja'}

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


# Dimensiones del SCL-90-R con la clave que guarda la plataforma
SCL90 = [
    ('SOM', 'Somatización (malestar físico)'), ('OBS', 'Obsesivo-compulsivo'), ('SI', 'Sensibilidad interpersonal'),
    ('DEP', 'Depresión'), ('ANS', 'Ansiedad'), ('HOS', 'Hostilidad'), ('FOB', 'Ansiedad fóbica'),
    ('PAR', 'Ideación paranoide'), ('PSIC', 'Psicoticismo'),
]
RESERVADO = 'Menos de tres personas con puntaje alto, o una cifra reservada para no identificar a nadie.'
SCL90_ESPERADO = 15  # %: alto es pasar el percentil 85, así que hasta ahí es lo que se espera en cualquier población
AREAS_CONGRUENCIA = [('Familia', 'Familia'), ('Relaciones', 'Relaciones con los demás'),
                     ('Autocuidado', 'Cuidado de sí mismo'), ('Ocupacional', 'Ocupación y proyectos')]


def perfil_scl90(fila):
    """{dimensión: 'BAJO' | 'MEDIO' | 'ALTO'} o None si no quedó calificada."""
    if (fila.get('sin_responder') or 0) > 9:  # la plataforma cuenta como «nada» lo que no se contestó
        return None
    v = fila.get('interpretacion')
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return None
    if not isinstance(v, dict) or any(plano(v.get(d)) not in ('BAJO', 'MEDIO', 'ALTO') for d, _ in SCL90):
        return None
    return {d: plano(v[d]) for d, _ in SCL90}


def perfil_adc(fila):
    """Ansiedad, depresión y congruencia desde las respuestas, con los mismos cortes del certificado individual
    (calcular-ansiedad.js y calcular-depresion.js de la plataforma). Una escala a medio contestar no se califica."""
    def completa(*grupos):
        return sum(1 for items in grupos for p, _ in items if not _contesto(fila, p)) <= 2
    p, salida = calcular_perfil_adc(fila), {}
    if completa(*ANSIEDAD_ITEMS.values()):
        puntaje = p['ansiedad']['general']['estandarizado']
        tope = 17 if plano(fila.get('cod_empresa')) == 'SITEL' else 13
        salida['ansiedad'] = 'alta' if puntaje > tope else 'normal' if puntaje >= 8 else 'baja'
    if completa(*DEPRESION_ITEMS.values()):
        salida['depresion'] = 'alta' if p['depresion']['general']['estandarizado'] > 17 else 'normal'
    areas = {a: p['congruencia']['areas'][a]['congruencia'] for a, _ in AREAS_CONGRUENCIA}
    if 'SIN CALIFICAR' not in areas.values():  # las cuatro o ninguna: así todas se calculan sobre las mismas personas
        salida['congruencia'] = {a: nivel in ('ALTO', 'MUY ALTO') for a, nivel in areas.items()}
    return salida or None


def resultados_psicologicos(personas):
    """SCL-90 y cuestionario de ansiedad, depresión y congruencia, de quienes los presentaron. Son tamizajes: el texto nunca
    los llama diagnósticos ni dice «apto» o «no apto». Que nadie tenga un puntaje alto se dice igual que cuando lo tienen 1 o 2:
    si fueran textos distintos, el segundo confirmaría que hay alguien."""
    total, salida = len(personas), []
    adc = [p['adc'] or {} for p in personas]
    for campo, nombre, etiquetas, nota in (
            ('ansiedad', 'Ansiedad', [('baja', 'Puntaje bajo'), ('normal', 'Puntaje en el rango normal'), ('alta', 'Puntaje alto')],
             'Cuestionario de tamizaje. Un puntaje alto no es un diagnóstico: indica que conviene una valoración por psicología.'),
            ('depresion', 'Depresión', [('normal', 'Sin indicios en el cuestionario'), ('alta', 'Puntaje alto')],
             'Cuestionario de tamizaje. Un puntaje alto no es un diagnóstico: indica que conviene una valoración por psicología.')):
        prueba = _prueba(campo, nombre, [a.get(campo) for a in adc], etiquetas, total, nota)
        if prueba:
            if not any(f['nombre'] == 'Puntaje alto' for f in prueba['filas']):
                prueba['filas'] = []
            salida.append({**prueba, 'vacio': RESERVADO})
    con = [a['congruencia'] for a in adc if a.get('congruencia')]
    if len(con) >= MINIMO_GRUPO:
        filas = [{'nombre': et, 'porcentaje': celda(sum(1 for c in con if c[a]), len(con)) or None} for a, et in AREAS_CONGRUENCIA]  # el 0 señala a todos
        salida.append({
            'id': 'congruencia', 'nombre': 'Congruencia alta entre lo que valora y lo que hace', 'cobertura': pct(len(con), total),
            'filas': filas if any(f['porcentaje'] is not None for f in filas) else [],
            'nota': 'Compara la importancia que la persona da a cada área de su vida con lo que hace en ella. Alta quiere decir que coinciden, no que el área le importe mucho.'})
    con = [p['scl90'] for p in personas if p['scl90']]
    if len(con) >= MINIMO_GRUPO:
        filas, _ = _publicar_casos([(et, sum(1 for s in con if s[d] == 'ALTO'), len(con)) for d, et in SCL90], '')
        salida.append({
            'id': 'scl90', 'nombre': 'SCL-90: puntaje alto por dimensión', 'cobertura': pct(len(con), total),
            'filas': filas + ([{'nombre': 'Otras dimensiones', 'porcentaje': None}] if 0 < len(filas) < len(SCL90) else []),
            'vacio': RESERVADO,
            'nota': 'Inventario de síntomas de los últimos días. «Alto» es superar el percentil 85 de la tabla de referencia para Colombia, según '
                    'el sexo; en una población cualquiera se espera hasta un 15 %. Los nombres de las dimensiones no son diagnósticos.'})
    return salida


def _prueba(clave, nombre, valores, etiquetas, total, nota=''):
    """Una prueba con su cobertura y sus resultados, o None si la tienen menos de MINIMO_GRUPO."""
    validos = [v for v in valores if v is not None]
    if len(validos) < MINIMO_GRUPO:
        return None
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
    return {'id': clave, 'nombre': nombre, 'cobertura': pct(len(validos), total), 'nota': nota, 'filas': filas}


def resultados_pruebas(personas):
    """Literal e): por cada prueba, qué parte de los evaluados se la hizo y cómo salió. Solo con MINIMO_GRUPO o más."""
    total = len(personas)
    pruebas = []

    def agregar(clave, nombre, valores, etiquetas, nota=''):
        prueba = _prueba(clave, nombre, valores, etiquetas, total, nota)
        if prueba:
            pruebas.append(prueba)

    agregar('audiometria', 'Audiometría', [p['audio'] for p in personas], [
        ('normal', 'Audición normal'), ('leve', 'Disminución leve'), ('moderada', 'Disminución moderada o mayor')],
        'Se clasifica por el oído más comprometido, con el diagnóstico escrito o, sin él, con el promedio de 500 a 3000 Hz. '
        'El tamizaje no reemplaza la audiometría clínica.')
    agregar('agudos', 'Audiometría: frecuencias agudas (4000 y 6000 Hz)', [p['agudos'] for p in personas], [
        ('conservado', 'Hasta 25 dB en los dos oídos'), ('elevado', 'Más de 25 dB en algún oído')],
        'Es donde suele comenzar el daño por ruido. Describe el trazado: no es un diagnóstico ni establece su causa.')
    agregar('visual', 'Evaluación visual', [p['visual'] for p in personas], [
        ('normal', 'Normal'), ('corregida', 'Alteración con corrección adecuada'),
        ('alterada', 'Alteración sin corregir o que requiere revisión')])
    agregar('voz', 'Evaluación de la voz', [p['voz'] for p in personas], [
        ('normal', 'Sin hallazgos'), ('alterada', 'Con hallazgos')])

    def rango_imc(v):
        return None if v is None else 'bajo' if v < 18.5 else 'normal' if v < 25 else 'sobrepeso' if v < 30 else 'obesidad'
    agregar('imc', 'Índice de masa corporal', [rango_imc(p['imc']) for p in personas], [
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
        agregar(campo, nombre, valores, [('normal', 'En el rango esperado'), ('alterada', 'Fuera del rango esperado')])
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


def _sin_relleno(form):
    """El formulario migrado de Wix guarda «Sí»/«No» (el actual, «SI»/«NO») y trae un «No» de relleno en lo que no
    preguntaba: contarlo como respuesta bajaba los porcentajes. Se reconoce por la fila, con 5 o más de su grafía."""
    preguntas = [c for c, _ in SINTOMAS + ANTECEDENTES + FAMILIARES] + ['enfermedades_laborales']
    if sum(1 for c in preguntas if form.get(c) in ('Sí', 'Si', 'No')) < 5:
        return form
    return {c: None if c in _NO_ESTABAN_EN_WIX and plano(v) == 'NO' else v for c, v in form.items()}


def _pct_si(personas, *columnas):
    """% que contestó Sí a alguna de las columnas, sobre quienes las contestaron; None si no se puede publicar."""
    con = [p['form'] for p in personas if any(_contesto(p['form'], c) for c in columnas)]
    return celda(sum(1 for f in con if any(es_si(f.get(c)) for c in columnas)), len(con))


COLUMNAS_CARGO = ('sintoma_osteo', 'sintoma_ruido', 'sintoma_sueno', 'dx_osteo', 'audio', 'visual')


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

def preparar_personas(historias, formularios, audios, visuales, voces, laboratorios, scl90=(), adc=()):
    """Una ficha por persona, uniendo todo por el id de la orden."""
    def por_orden(filas, columna='orden_id'):
        indice = {}
        for f in filas:
            indice.setdefault(f.get(columna), []).append(f)
        return indice
    forms, aud, vis = por_orden(formularios, 'wix_id'), por_orden(audios), por_orden(visuales)
    voz, lab, scl, psi = por_orden(voces), por_orden(laboratorios), por_orden(scl90), por_orden(adc)

    def primero(filas, clasificar):
        return next((c for c in map(clasificar, filas) if c), None)
    personas = []
    for h in una_por_persona(historias):
        oid = h.get('_id')
        form = _sin_relleno((forms.get(oid) or [{}])[0])
        personas.append({
            'form': form, 'dx': diagnosticos_de(h), 'concepto': grupo_concepto(h.get('mdConceptoFinal')),
            'cargo': h.get('cargo') or form.get('empresa1') or form.get('profesion_oficio') or '',
            'riesgos': riesgos_de(form.get('riesgos_actuales')),
            'riesgos_antes': riesgos_de(form.get('riesgos_anteriores')),
            'audio': primero(aud.get(oid, []), clasificar_audiometria),
            'agudos': primero(aud.get(oid, []), caida_agudos),
            'visual': primero(vis.get(oid, []), clasificar_visual),
            'voz': primero(voz.get(oid, []), clasificar_voz),
            'scl90': primero(scl.get(oid, []), perfil_scl90), 'adc': primero(psi.get(oid, []), perfil_adc),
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
    filas, _ = _publicar_casos(conteos, otros)
    # También si nadie lo refirió: con pocas opciones, distinguir «ninguno» de «1 o 2» nombra lo que se reservó
    return filas + ([{'nombre': otros, 'porcentaje': None}] if len(filas) < len(conteos) else [])


def _distribucion(valores, etiquetas, total):
    conteos = [(et, sum(1 for v in valores if v == k)) for k, et in etiquetas]
    falta = total - sum(c for _, c in conteos)
    filas = particion(conteos + [('No reporta', falta)], total)
    for f in filas:
        if f['nombre'] == 'No reporta':
            f['sinDato'] = True
    return filas


# ---------------------------------------------------------------- evaluaciones y conceptos

CONCEPTOS = [('sin', 'Apto sin restricciones'), ('con', 'Apto con recomendaciones o restricciones'),
             ('incompatible', 'Incompatible con las exigencias del cargo'), ('aplazado', 'Aplazado o pendiente'),
             ('deterioro', 'No presenta deterioro físico por la actividad laboral'), ('otro', 'Otro concepto')]


def grupo_concepto(valor):
    """El médico lo escribe de muchas formas. Las reglas de grupoConcepto (pregunta-empresa.js), con fila propia para
    «no presenta deterioro», que es el concepto habitual al egreso."""
    c = plano(valor).rstrip('. ')
    if not c:
        return None
    if re.search(r'\bNO (ES )?(APT[OA]|ELEGIBLE)', c) or 'INCOMPATIBLE' in c:
        return 'incompatible'
    if 'PENDIENTE' in c or 'APLAZAD' in c:
        return 'aplazado'
    if 'DETERIORO' in c:  # no habla de la aptitud para el cargo: es el de egreso y de algunos periódicos
        return 'deterioro' if c.startswith('NO PRESENTA DETERIORO') else 'otro'
    negado = r'\b(SIN|NI|NO (PRESENTA|REQUIERE|TIENE))( NINGUNA| NINGUN TIPO DE)? (RESTRICCION|RECOMENDACION)(ES)?( [YO] (RESTRICCION|RECOMENDACION)(ES)?$)?'
    if re.search('RESTRICCION|RECOMENDACION', re.sub(negado, '', c)) or 'AJUSTES RAZONABLES' in c:
        return 'con'
    return 'sin' if re.match(r'(APT[OA]|ELEGIBLE|PUEDE|EXAMEN PERIODICO\. PUEDE)\b', c) else 'otro'


def tipo_examen(valor):
    t = plano(valor)
    for patron, nombre in ((r'POST?\W*INCAPACIDAD', 'Posincapacidad'), (r'EGRESO|RETIRO', 'Egreso'), (r'PER\w*DIC', 'Periódico'),
                           (r'INGRESO|PREOCUPACIONAL', 'Ingreso'), (r'RECOMENDACION|SEGU?I?MIENTO|REUBICACI|RESTRICCION', 'Seguimiento y recomendaciones')):
        if re.search(patron, t):
            return nombre
    return 'Otros exámenes'


def evaluaciones(historias, hoy=None):
    """Por tipo de examen: qué parte de los realizados es y a cuántas de las personas citadas se les hizo. No es un dato de salud,
    pero los tipos con menos de MINIMO_GRUPO personas van juntos. Lo que está citado para después no cuenta como falta."""
    hoy = hoy or datetime.now(timezone(timedelta(hours=-5))).strftime('%Y-%m-%d')
    grupos = {}
    for h in historias:
        fecha = h.get('fechaAtencion')
        dia = fecha.astimezone(timezone(timedelta(hours=-5))) if getattr(fecha, 'tzinfo', None) else fecha
        hecho = plano(h.get('atendido')) == 'ATENDIDO'
        if not hecho and str(dia or '')[:10] >= hoy:
            continue
        persona = re.sub(r'[^A-Z0-9]', '', plano(h.get('numeroId'))) or f"_{h.get('_id')}"
        gente = grupos.setdefault(tipo_examen(h.get('tipoExamen')), {})
        gente[persona] = gente.get(persona, 0) + hecho
    otros = grupos.pop('Otros exámenes', {})
    for nombre in [n for n, g in grupos.items() if len(g) < MINIMO_GRUPO]:
        otros.update({(nombre, p): x for p, x in grupos.pop(nombre).items()})
    if otros:
        grupos['Otros exámenes'] = otros
    hechos = sum(sum(g.values()) for g in grupos.values())
    return [{'nombre': n, 'porcentaje': pct(sum(g.values()), hechos), 'asistencia': pct(sum(1 for x in g.values() if x), len(g))}
            for n, g in sorted(grupos.items(), key=lambda g: (g[0] == 'Otros exámenes', -sum(g[1].values()), g[0]))]


def conceptos_medicos(personas):
    """La empresa recibe el concepto de cada trabajador, así que no es reservado; aun así, los de 1 o 2 van juntos."""
    conteos = [(et, sum(1 for p in personas if p['concepto'] == k)) for k, et in CONCEPTOS]
    grandes = [(et, c) for et, c in conteos if c >= MINIMO_CASOS and et != 'Otro concepto']
    falta = sum(1 for p in personas if p['concepto'] is None)
    otros = len(personas) - falta - sum(c for _, c in grandes)
    filas = [{'nombre': et, 'porcentaje': pct(c, len(personas))} for et, c in grandes + ([('Otros conceptos', otros)] if otros else [])]
    return filas + ([{'nombre': 'Sin concepto registrado', 'porcentaje': pct(falta, len(personas)), 'sinDato': True}] if falta else [])


def _frecuencia(valor):
    t = plano(valor)
    for inicio, clave in (('NUNCA', 'nunca'), ('OCASIONAL', 'ocasional'), ('+', '2+'), ('MAS DE', '2+'), ('DOS O MAS', '2+'), ('1 ', '1'), ('2 ', '2+')):
        if t.startswith(inicio):
            return clave
    return None


FRECUENCIAS = [('nunca', 'Nunca'), ('ocasional', 'Ocasionalmente'), ('1', '1 día a la semana'), ('2+', '2 o más días a la semana')]


def habitos(personas):
    salida = []
    for clave, nombre, campo in (('ejercicio', 'Actividad física', 'ejercicio'), ('licor', 'Consumo de licor', 'consumo_licor')):
        valores = [f for f in (_frecuencia(p['form'].get(campo)) for p in personas) if f]
        if len(valores) < MINIMO_GRUPO:
            continue
        filas = particion([(et, valores.count(k)) for k, et in FRECUENCIAS], len(valores), 'Otras frecuencias')
        if len(filas) > 1:  # una sola fila diría lo que respondió cada uno
            salida.append({'id': clave, 'nombre': nombre, 'cobertura': pct(len(valores), len(personas)), 'filas': filas})
    return salida


def por_vigilar(personas):
    """Por sistema, quiénes refieren algún síntoma, antecedente o hábito. No se cruza con los diagnósticos: la resta diría
    quiénes no tienen uno. Si se reservó cualquiera de sus preguntas, por la razón que sea, el sistema va sin cifra:
    sumarla o dejarla por fuera permitiría deducirla, y distinguir el motivo diría si fueron pocos o casi todos."""
    filas, ocultos = [], False
    for sid, columnas in PREGUNTAS_SISTEMA.items():
        hechas = [c for c in columnas if sum(1 for p in personas if _contesto(p['form'], c)) >= MINIMO_GRUPO]
        valor = _pct_si(personas, *hechas) if hechas and all(_pct_si(personas, c) for c in hechas) else None
        if valor:
            filas.append({'id': sid, 'nombre': NOMBRE_SISTEMA[sid], 'porcentaje': valor})
        else:
            ocultos = True
    filas.sort(key=lambda f: (-f['porcentaje'], f['nombre']))
    return filas + ([{'id': None, 'nombre': 'Otros sistemas', 'porcentaje': None}] if filas and ocultos else [])


def _hogar(form):
    n = _numero(form.get('personas_hogar'))
    return None if n is None else 'solo' if n <= 1 else '2-3' if n <= 3 else '4-5' if n <= 5 else '6+'


def _estrato(form):
    """(estrato, si es estimado). Manda lo que respondió el trabajador; si falta, el estrato oficial de la manzana
    de su dirección, que deduce la plataforma (formularios.estrato_deducido: solo Bogotá y Medellín)."""
    for campo in ('estrato', 'estrato_deducido'):
        e = str(form.get(campo) or '').strip()
        if e in {'1', '2', '3', '4', '5', '6'}:
            return e, campo == 'estrato_deducido'
    return '', False


_ZONAS = None
_SIN_ZONA = 'Zona sin nombre'  # dos polígonos de Medellín no lo traen


def mapas_de_residencia(personas, maximo=2):
    """Mapa de calor de las localidades o comunas donde viven, de las ciudades con más evaluados ubicados por su
    dirección. Las zonas con 1 o 2 personas se ven igual que las vacías y van juntas en «Otras localidades»."""
    global _ZONAS
    if _ZONAS is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mapa_zonas.json'), encoding='utf-8') as f:
            _ZONAS = json.load(f)
    por_ciudad = {}
    for p in personas:
        ciudad = p['form'].get('zona_ciudad')
        if ciudad in _ZONAS:
            zona = str(p['form'].get('localidad') or '').strip()
            conteo = por_ciudad.setdefault(ciudad, {})
            conteo[zona] = conteo.get(zona, 0) + 1
    salida = []
    for ciudad, conteo in sorted(por_ciudad.items(), key=lambda c: (-sum(c[1].values()), c[0])):
        total, c = sum(conteo.values()), _ZONAS[ciudad]
        if total < MINIMO_COMPARAR or len(salida) == maximo:
            break
        nombres = {z['id']: z['nombre'] for z in c['zonas']}
        otras = 'Otras localidades' if c['etiqueta'] == 'localidad' else 'Otras comunas'
        por_zona = {}
        for z, n in conteo.items():
            nombre = nombres.get(z) or _SIN_ZONA
            por_zona[nombre] = por_zona.get(nombre, 0) + n
        filas = particion(list(por_zona.items()), total, otras)
        visibles = sorted((f for f in filas if f['nombre'] not in (otras, _SIN_ZONA)), key=lambda f: (-f['porcentaje'], f['nombre']))
        # El mapa muestra cuáles zonas quedaron en blanco. Si son pocas para las personas que faltan, se sabría que en
        # cada una viven 1 o 2: se deja en blanco otra más
        while visibles:
            en_blanco = len(c['zonas']) - len(visibles)
            faltan = total - sum(por_zona[f['nombre']] for f in visibles)
            if not 2 * en_blanco - 1 <= faltan <= 2 * en_blanco or not faltan:
                break
            menor = por_zona[visibles[-1]['nombre']]  # las empatadas salen juntas: el orden del desempate también es una pista
            visibles = [f for f in visibles if por_zona[f['nombre']] != menor]
        ocultas = pct(total - sum(por_zona[f['nombre']] for f in visibles), total)
        if not visibles:
            continue
        mayor = visibles[0]['porcentaje']
        lugar = {f['nombre']: (i + 1, f['porcentaje']) for i, f in enumerate(visibles)}
        zonas = []
        for z in c['zonas']:
            if 'd' not in z:
                continue
            puesto, valor = lugar.get(z['nombre'], (None, None)) if z['id'] else (None, None)
            zonas.append({'nombre': z['nombre'] or _SIN_ZONA, 'd': z['d'], 'x': z['x'], 'y': z['y'], 'porcentaje': valor,
                          # 1 a 5, de claro a oscuro, según la zona con más personas; 0 no se pinta
                          'tono': 0 if valor is None else min(5, int(valor / mayor * 5) + 1),
                          'puesto': puesto if puesto and puesto <= 8 else None})
        dibujadas = {z['nombre'] for z in zonas}
        lista = [{'nombre': f"{i + 1}. {f['nombre']}" + ('' if f['nombre'] in dibujadas else ' (fuera del mapa)'), 'porcentaje': f['porcentaje']} for i, f in enumerate(visibles[:8])]
        sobra = sum(f['porcentaje'] for f in visibles[8:]) + ocultas
        if sobra > 0.001:
            lista.append({'nombre': otras, 'porcentaje': sobra, 'sinDato': True})
        salida.append({'id': ciudad, 'ciudad': c['nombre'], 'etiqueta': c['etiqueta'], 'ancho': c['ancho'], 'alto': c['alto'],
                       'zonas': zonas, 'filas': lista, 'cobertura': pct(total, len(personas))})
    return salida


def construir_informe(personas, historias=()):
    """Todo lo que publica el informe además de las distribuciones de siempre. Sin un solo dato individual."""
    total = len(personas)
    detalle = total >= MINIMO_GRUPO
    r = {'detalle': detalle, 'hay_estrato': False, 'hay_hogar': False, 'hay_exposicion': False, 'hay_antecedentes': False}

    if not detalle:
        return {**r, 'estrato': [], 'estrato_nota': '', 'hogar': [], 'mapas': [], 'limitaciones': [
            f'Se evaluaron menos de {MINIMO_GRUPO} trabajadores. No se publican sus datos sociodemográficos ni de salud porque '
            'permitirían identificarlos (Resolución 1843 de 2025, art. 20).']}

    r['evaluaciones'] = evaluaciones(historias)
    r['conceptos'] = conceptos_medicos(personas)
    con_origen = [_estrato(p['form']) for p in personas]
    estratos = [e for e, _ in con_origen]
    r['hay_estrato'] = any(estratos)
    conocidos, estimados = sum(1 for e in estratos if e), sum(1 for _, est in con_origen if est)
    r['estrato_nota'] = (
        '' if not estimados else
        'Estimado con el estrato oficial de la manzana donde queda la vivienda.' if estimados == conocidos else
        'Lo que respondió cada trabajador o, si no lo indicó, el estrato oficial de la manzana donde queda su vivienda.')
    r['mapas'] = mapas_de_residencia(personas)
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
    r['familiares'] = _reportan(personas, FAMILIARES, 'Otros antecedentes')
    r['habitos'] = habitos(personas)
    r['pruebas'] = resultados_pruebas(personas)
    r['psicologicas'] = resultados_psicologicos(personas)

    # f) diagnósticos
    conteo, nombres = {}, {}
    for p in personas:
        for dx in p['dx']:
            if _DX_SENSIBLE.search(plano(dx)):
                continue
            conteo[plano(dx)] = conteo.get(plano(dx), 0) + 1
            nombres.setdefault(plano(dx), dx.capitalize() if not re.search(r'\d', dx) else dx)
    filas, _ = _publicar_casos([(nombres[k], c, total) for k, c in conteo.items()], 'Otros diagnósticos')
    # La fila sin cifra va siempre: si faltara, se leería que nadie tiene ningún otro diagnóstico
    r['diagnosticos'] = filas[:15] + [{'nombre': 'Otros diagnósticos', 'porcentaje': None}]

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
    filas, _ = _publicar_casos([(NOMBRE_SISTEMA[s], c, total) for s, c in casos.items()], 'Otros sistemas')
    r['sve'] = [{'id': ids[f['nombre']], **f} for f in filas] + ([{'id': None, 'nombre': 'Otros sistemas', 'porcentaje': None}] if len(filas) < len(casos) else [])

    r['por_vigilar'] = por_vigilar(personas)

    r['encuesta_cobertura'] = pct(sum(1 for p in con_form if any(_contesto(p['form'], c) for c, _ in SINTOMAS)), total)
    r['limitaciones'] = _limitaciones(r)
    r['analisis'] = _analisis(r)
    r['recomendaciones'] = _recomendaciones(r)
    return r


def _limitaciones(r):
    l = []
    if not r['hay_estrato']:
        l.append('No hay datos del estrato socioeconómico en las evaluaciones de este período.')
    elif r['estrato_nota']:
        l.append('El estrato de quienes no lo indicaron es una estimación a partir de su dirección, disponible en Bogotá y Medellín.')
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
        a.append('La frecuencia de los diagnósticos y las pruebas alteradas no se publica: son de muy pocas personas o de ninguna, o permitiría identificar a alguien.')
    seguir = [f for f in r['por_vigilar'] if f['porcentaje'] is not None and f['porcentaje'] >= PREVALENCIA_RELEVANTE][:2]
    if seguir:
        a.append('Hay trabajadores que refieren síntomas, antecedentes o hábitos y conviene dirigir a ellos la prevención: ' +
                 ' y '.join(f"{f['nombre'].lower()} ({fmt(f['porcentaje'])} de quienes respondieron)" for f in seguir) + '.')
    a += _analisis_psicologico(r)
    a.append('Estos resultados describen asociaciones en la población evaluada; no establecen el origen laboral de ninguna condición.')
    return a


def _puntajes_altos(r):
    """[(nombre, % con puntaje alto, desde cuánto llama la atención)] de lo publicable en las pruebas psicológicas."""
    salida = []
    for p in r['psicologicas']:
        if p['id'] in ('ansiedad', 'depresion'):
            alto = next((f['porcentaje'] for f in p['filas'] if f['nombre'] == 'Puntaje alto'), None)
            if alto:
                salida.append((p['nombre'], alto, PREVALENCIA_RELEVANTE))
        elif p['id'] == 'scl90':
            salida += [(f"{f['nombre']} (SCL-90)", f['porcentaje'], SCL90_ESPERADO) for f in p['filas'][:2] if f['porcentaje'] is not None]
    return salida


def _analisis_psicologico(r):
    altos = _puntajes_altos(r)
    if not altos:
        return []
    return ['En las pruebas psicológicas, de quienes las presentaron, obtuvo un puntaje alto: ' +
            '; '.join(f'{n[0].lower() + n[1:]}, el {fmt(v)}' for n, v, _ in altos) + '. Son tamizajes: indican a quién conviene '
            'ofrecer una valoración por psicología y no equivalen a un diagnóstico.']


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
    llaman = [(n, v) for n, v, desde in _puntajes_altos(r) if v > desde]
    if llaman:
        salida.append({'motivo': 'Pruebas psicológicas con puntaje alto: ' + '; '.join(f'{n[0].lower() + n[1:]}, {fmt(v)}' for n, v in llaman),
                       'texto': 'Ofrecer valoración por psicología, voluntaria y confidencial, a través de la EPS, y acciones de bienestar y manejo del '
                                'estrés para toda la población. Estos resultados no reemplazan la batería de riesgo psicosocial (Resolución 2764 de '
                                '2022) ni pueden usarse para decidir sobre el empleo de nadie.'})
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
    reservadas = any(f['porcentaje'] is None for f in r['sintomas'] + r['condiciones'] + r['sve']) or any(not p['filas'] for p in r['pruebas']) or \
        any(f['porcentaje'] is None for p in r['psicologicas'] for f in p['filas']) or any(not p['filas'] for p in r['psicologicas'])
    if reservadas:
        salida.append({'motivo': 'Hay cifras reservadas',
                       'texto': 'Algunas cifras no se publican: son de muy pocas personas o de ninguna, o permitirían identificar a alguien. Definir con el médico de la IPS las '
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


_POR_CARGO = {
    'riesgosCargo': ('los factores de riesgo que señala cada cargo', [(f[0], f[1]) for f in FACTORES_RIESGO]),
    'sintomasCargo': ('los síntomas por cargo', [('sintoma_osteo', 'dolor de espalda u hormigueos'), ('sintoma_ruido', 'molestia por ruido'),
                                                 ('sintoma_sueno', 'problemas de sueño')]),
    'hallazgosCargo': ('los hallazgos del examen por cargo', [('audio', 'audiometría alterada'), ('visual', 'visión alterada'),
                                                              ('dx_osteo', 'diagnóstico osteomuscular')]),
}


def graficos(distribuciones, r):
    """{tipo: (qué muestra, [líneas])} de cada gráfico del informe con algo publicable, en su orden. De aquí salen las
    recomendaciones de la IA: solo ve las cifras que se imprimen en el PDF."""
    if not r['detalle']:
        return {}
    salida = {}

    def agregar(tipo, titulo, filas):
        lineas = [f"{f['nombre']}: {f['porcentaje']:.1f}%" for f in filas if f['porcentaje'] is not None and not f.get('sinDato')][:15]
        if lineas:
            salida[tipo] = (titulo, lineas)

    def por_cargo(tipo):
        titulo, columnas = _POR_CARGO[tipo]
        lineas = []
        for c in r['por_cargo']:
            valores = c['riesgos'] if tipo == 'riesgosCargo' else c
            cifras = [f'{n.lower()} {valores[k]:.1f}%' for k, n in columnas if valores.get(k) is not None]
            if cifras:
                lineas.append(f"{c['cargo']}: {', '.join(cifras)}")
        if lineas:
            salida[tipo] = (titulo, lineas)
    if r['evaluaciones']:
        salida['evaluaciones'] = ('los exámenes realizados y la asistencia a las citas', [
            f"{f['nombre']}: {f['porcentaje']:.1f}% de los exámenes; asistió el {f['asistencia']:.1f}% de los citados" for f in r['evaluaciones']])
    agregar('conceptos', 'los conceptos médicos emitidos', r['conceptos'])
    for tipo, titulo, filas in (
            ('genero', 'la distribución por sexo', distribuciones['genero']), ('edad', 'la distribución por edad', distribuciones['edad']),
            ('estadoCivil', 'la distribución por estado civil', distribuciones['estadoCivil']),
            ('nivelEducativo', 'la distribución por nivel educativo', distribuciones['nivelEducativo']),
            ('hijos', 'la distribución por número de hijos', distribuciones['hijos']),
            ('estrato', 'la distribución por estrato socioeconómico de la vivienda', r['estrato']),
            ('ciudad', 'la distribución por ciudad de residencia', distribuciones['ciudadResidencia']),
            ('hogar', 'el número de personas en el hogar', r['hogar']),
            *((f"mapa{m['id']}", f"la {m['etiqueta']} donde viven los trabajadores en {m['ciudad']}", m['filas']) for m in r['mapas']),
            ('profesion', 'la distribución por profesión u oficio', distribuciones['profesionUOficio']),
            ('antecedentes', 'los factores de riesgo que los trabajadores tuvieron en trabajos anteriores', r['antecedentes']),
            ('exposicion', 'los factores de riesgo que los trabajadores señalan en su cargo actual', r['exposicion'])):
        agregar(tipo, titulo, filas)
    if r['hay_exposicion']:
        por_cargo('riesgosCargo')
    por_cargo('sintomasCargo')
    por_cargo('hallazgosCargo')
    agregar('sintomas', 'los síntomas que reportan los trabajadores', r['sintomas'])
    agregar('condiciones', 'los antecedentes de salud y hábitos que reportan los trabajadores', r['condiciones'])
    agregar('familiares', 'los antecedentes familiares que reportan los trabajadores', r['familiares'])
    for h in r['habitos']:
        agregar(h['id'], f"la frecuencia de «{h['nombre']}» que reportan los trabajadores", h['filas'])
    for p in r['pruebas']:
        agregar(p['id'], f"el resultado de «{p['nombre']}»", p['filas'])
    for p in r['psicologicas']:
        agregar(p['id'], f"el resultado del tamizaje psicológico «{p['nombre']}» (no es un diagnóstico)", p['filas'])
    agregar('diagnosticos', 'los diagnósticos más comunes', r['diagnosticos'])
    agregar('sve', 'los trabajadores con hallazgos por sistema en vigilancia', r['sve'])
    agregar('porVigilar', 'los trabajadores que refieren síntomas, antecedentes o hábitos de cada sistema, a quienes conviene dirigir la prevención', r['por_vigilar'])
    return salida


TEORIA = {
    'marcoGeneral': {
        'titulo': 'Marco General',
        'descripcion': 'BIENESTAR Y SALUD LABORAL S.A.S entrega este diagnóstico general de salud en cumplimiento de los artículos 4 '
                       '(literal g) y 20 de la Resolución 1843 de 2025 del Ministerio del Trabajo. Es insumo para los programas de medicina '
                       'preventiva y del trabajo de la empresa y para su Sistema de Gestión de Seguridad y Salud en el Trabajo (Decreto 1072 de '
                       '2015 y Resolución 0312 de 2019). Se presenta de forma general: no contiene datos personales ni individualizados.'
    },
    # Títulos y vigencia revisados el 30-dic-2026 en los normogramas oficiales (la Resolución 2400 de 1979 y el Decreto 676 de
    # 2020, por búsqueda y porque otras normas vigentes los citan). Al expedirse una norma nueva, actualizar aquí.
    'marcoLegal': [
        {'grupo': 'Seguridad social y riesgos laborales', 'normas': [
            ('Constitución Política, artículos 15, 25, 48, 49 y 53', 'Intimidad, trabajo en condiciones dignas, seguridad social, salud y principios mínimos del trabajo.'),
            ('Ley 9 de 1979, Título III', 'Medidas sanitarias. Normas para preservar la salud de las personas en sus ocupaciones.'),
            ('Resolución 2400 de 1979', 'Vivienda, higiene y seguridad en los establecimientos de trabajo.'),
            ('Ley 100 de 1993', 'Crea el Sistema de Seguridad Social Integral.'),
            ('Decreto Ley 1295 de 1994', 'Determina la organización y administración del Sistema General de Riesgos Laborales.'),
            ('Ley 361 de 1997', 'Integración social de las personas en situación de discapacidad y protección de su empleo.'),
            ('Ley 776 de 2002', 'Organización, administración y prestaciones del Sistema General de Riesgos Laborales.'),
            ('Ley 1562 de 2012', 'Modifica el Sistema de Riesgos Laborales y define enfermedad laboral, accidente de trabajo y seguridad y salud en el trabajo.'),
            ('Ley 1503 de 2011', 'Seguridad vial y Plan Estratégico de Seguridad Vial de las empresas.'),
        ]},
        {'grupo': 'Igualdad, familia y tiempo de trabajo', 'normas': [
            ('Código Sustantivo del Trabajo', 'Igualdad de los trabajadores (art. 10) y prohibiciones (art. 60), entre otras reglas.'),
            ('Ley 931 de 2004', 'Prohíbe discriminar por edad en el acceso al trabajo.'),
            ('Ley 1221 de 2008', 'Promueve y regula el teletrabajo.'),
            ('Ley 1496 de 2011', 'Igualdad salarial entre mujeres y hombres.'),
            ('Ley 2114 de 2021', 'Licencias de maternidad, paternidad y parentales.'),
            ('Ley 2191 de 2022', 'Derecho a la desconexión laboral.'),
            ('Ley 2365 de 2024', 'Prevención y atención del acoso sexual en el trabajo.'),
            ('Ley 2466 de 2025', 'Reforma laboral. Incluye horarios flexibles por responsabilidades de cuidado.'),
        ]},
        {'grupo': 'Sistema de Gestión de Seguridad y Salud en el Trabajo', 'normas': [
            ('Decreto 1072 de 2015', 'Decreto Único Reglamentario del Sector Trabajo. El artículo 2.2.4.6.12 obliga al empleador a mantener el informe de condiciones de '
             'salud con el perfil sociodemográfico, y el 2.2.4.6.13 a conservar los perfiles epidemiológicos por lo menos 20 años desde que termina la relación laboral.'),
            ('Resolución 0312 de 2019', 'Estándares mínimos del Sistema de Gestión, entre ellos la descripción sociodemográfica y el diagnóstico de condiciones de salud.'),
        ]},
        {'grupo': 'Evaluaciones médicas y enfermedad laboral', 'normas': [
            ('Resolución 1843 de 2025', 'Regula las evaluaciones médicas ocupacionales y la historia clínica ocupacional. El artículo 20 define el contenido de este '
             'diagnóstico. Derogó las Resoluciones 2346 de 2007 y 1918 de 2009.'),
            ('Decreto 1477 de 2014', 'Tabla de enfermedades laborales, modificada por los Decretos 676 de 2020 y 1036 de 2026.'),
            ('Resolución 2844 de 2007', 'Adopta guías de atención integral de salud ocupacional basadas en la evidencia, entre ellas las de desórdenes musculoesqueléticos '
             'e hipoacusia por ruido.'),
        ]},
        {'grupo': 'Hábitos, enfermedades crónicas y ambiente de trabajo', 'normas': [
            ('Ley 1335 de 2009', 'Control del tabaco y ambientes libres de humo, extendida a vapeadores por la Ley 2354 de 2024.'),
            ('Ley 1355 de 2009', 'Declara la obesidad enfermedad crónica y promueve la actividad física.'),
            ('Ley 1566 de 2012', 'Atención integral a las personas que consumen sustancias psicoactivas.'),
            ('Resolución 3280 de 2018', 'Rutas de promoción y mantenimiento de la salud a cargo de las EPS.'),
            ('Resolución 40286 de 2026', 'Reglamento Técnico de Iluminación y Alumbrado Público (RETILAP).'),
        ]},
        {'grupo': 'Salud mental y riesgo psicosocial', 'normas': [
            ('Ley 1010 de 2006', 'Medidas para prevenir, corregir y sancionar el acoso laboral.'),
            ('Resolución 2646 de 2008', 'Identificación, evaluación, prevención, intervención y monitoreo de los factores de riesgo psicosocial en el trabajo.'),
            ('Ley 1616 de 2013', 'Ley de salud mental, modificada por la Ley 2460 de 2025.'),
            ('Resolución 2764 de 2022', 'Adopta la batería de instrumentos para evaluar los factores de riesgo psicosocial y sus protocolos de intervención.'),
            ('Decreto 728 de 2025', 'Adiciona al Decreto 1072 de 2015 la promoción de la salud mental y la prevención del consumo de sustancias psicoactivas en el trabajo.'),
            ('Resolución 3461 de 2025', 'Conformación y funcionamiento del Comité de Convivencia Laboral.'),
            ('Decreto 1040 de 2026', 'Adiciona al Decreto 1072 de 2015 las reglas sobre acoso, violencia y discriminación en el trabajo.'),
        ]},
        {'grupo': 'Historia clínica, ética y datos personales', 'normas': [
            ('Ley 23 de 1981', 'Normas en materia de ética médica, incluido el secreto profesional.'),
            ('Resolución 1995 de 1999', 'Manejo de la historia clínica, modificada por la Resolución 839 de 2017.'),
            ('Ley 1090 de 2006', 'Ejercicio de la psicología y secreto profesional del psicólogo.'),
            ('Ley 1581 de 2012', 'Protección de datos personales, reglamentada por el Decreto 1377 de 2013 (compilado en el Decreto 1074 de 2015). Los datos de '
             'salud son sensibles.'),
            ('Ley 2015 de 2020', 'Historia clínica electrónica interoperable.'),
            ('Resolución 1644 de 2026', 'Requisitos de la telesalud y de la atención en la modalidad de telemedicina.'),
        ]},
    ],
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
