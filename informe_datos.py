"""Consultas del informe de condiciones de salud. Solo lectura."""
import os

from adc_scoring import ANSIEDAD_ITEMS, CONGRUENCIA_ITEMS, DEPRESION_ITEMS

# Lo que usan los Excel internos. Nunca SELECT *: la historia trae foto, firma, transcripción, tokens…
COLUMNAS_HISTORIA = [
    '_id', 'numeroId', 'primerNombre', 'segundoNombre', 'primerApellido', 'segundoApellido', 'ciudad', 'empresa',
    'subempresa', 'centro_de_costo', 'cargo', 'tipoExamen', 'examenes', 'fechaConsulta', 'fechaAtencion', 'medico',
    'atendido', 'mdConceptoFinal', 'mdDx1', 'mdDx2', 'mdRecomendacionesMedicasAdicionales',
    'mdObservacionesCertificado', 'observaciones_siigo', 'talla', 'peso',
]
COLUMNAS_FORMULARIO_EXCEL = [
    'wix_id', 'numero_id', 'primer_nombre', 'primer_apellido', 'genero', 'ciudad_residencia', 'empresa', 'edad',
    'fecha_nacimiento', 'profesion_oficio', 'md_recomendaciones_medicas', 'md_observaciones_certificado',
]
_SIN_TRAER = {'foto', 'firma', 'firma_url', 'foto_url', 'direccion', 'lat', 'lng', 'consentimiento_ip',
              'consentimiento_user_agent', 'celular', 'email'}

# cooc37 está en la calificación, pero el cuestionario nunca la preguntó y no existe como columna
_PREGUNTAS_ADC = [p for escala in (ANSIEDAD_ITEMS, DEPRESION_ITEMS, CONGRUENCIA_ITEMS) for items in escala.values()
                  for p, _ in items if p != 'cooc37']
_ITEMS_SCL90 = ', '.join(f"NULLIF(item{i}::text, '')" for i in range(1, 91))


def conectar():
    import psycopg2
    clave = os.getenv('POSTGRES_PASSWORD')
    if not clave:
        raise RuntimeError('POSTGRES_PASSWORD no configurada')
    return psycopg2.connect(
        host=os.getenv('POSTGRES_HOST', 'bslpostgres-do-user-19197755-0.k.db.ondigitalocean.com'),
        port=int(os.getenv('POSTGRES_PORT', '25060')), user=os.getenv('POSTGRES_USER', 'doadmin'), password=clave,
        database=os.getenv('POSTGRES_DB', 'defaultdb'), sslmode='require', connect_timeout=10,
        options='-c default_transaction_read_only=on -c statement_timeout=60000')


def cuenta(usuario_id):
    """Cómo está HOY la cuenta en la plataforma: pudo suspenderse o cambiar después de entrar."""
    from psycopg2.extras import RealDictCursor
    conn = conectar()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""SELECT rol, estado, empresas_excluidas, cuota_ordenes, solo_revisar FROM usuarios
                        WHERE id = %s AND tenant_id = 'bsl' AND activo = true""", (usuario_id,))
        return dict(cur.fetchone() or {})
    finally:
        conn.close()


def traer(cod_empresa, fecha_inicio, fecha_fin):
    """Todo lo del período. Un error sube: un informe con datos a medias es peor que ninguno."""
    from psycopg2.extras import RealDictCursor
    conn = conectar()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT empresa, nit FROM empresas WHERE cod_empresa = %s AND tenant_id = 'bsl'", (cod_empresa,))
        empresa = dict(cur.fetchone() or {})
        # Días completos de Colombia, los dos extremos incluidos
        cur.execute(f"""
            SELECT {', '.join('"%s"' % c for c in COLUMNAS_HISTORIA)} FROM "HistoriaClinica"
             WHERE "codEmpresa" = %s AND tenant_id = 'bsl' AND deleted_at IS NULL
               AND "fechaAtencion" >= (%s::date)::timestamp AT TIME ZONE 'America/Bogota'
               AND "fechaAtencion" <  (%s::date + 1)::timestamp AT TIME ZONE 'America/Bogota'
             ORDER BY "fechaAtencion" DESC""", (cod_empresa, fecha_inicio, fecha_fin))
        historias = [dict(r) for r in cur.fetchall()]
        ids = [h['_id'] for h in historias]

        # Las columnas nuevas del formulario (estrato, riesgos…) existen desde su migración: se traen si están
        cur.execute("""SELECT column_name FROM information_schema.columns
                        WHERE table_schema = 'public' AND table_name = 'formularios'""")
        columnas = [r['column_name'] for r in cur.fetchall() if r['column_name'] not in _SIN_TRAER]
        cur.execute(f"""SELECT {', '.join('"%s"' % c for c in columnas)} FROM formularios
                         WHERE wix_id = ANY(%s) AND tenant_id = 'bsl' AND deleted_at IS NULL
                         ORDER BY fecha_registro DESC NULLS LAST""", (ids,))
        formularios = [dict(r) for r in cur.fetchall()]

        def por_orden(tabla, cols):
            cur.execute(f"""SELECT orden_id, {cols} FROM {tabla} WHERE orden_id = ANY(%s) AND tenant_id = 'bsl'
                              AND deleted_at IS NULL ORDER BY created_at DESC NULLS LAST""", (ids,))
            return [dict(r) for r in cur.fetchall()]
        tonos = ', '.join(f'aereo_{o}_{f}' for o in ('od', 'oi') for f in (500, 1000, 2000, 3000, 4000, 6000))
        return {
            'empresa': empresa, 'historias': historias, 'formularios': formularios,
            'audios': por_orden('audiometrias', f'diagnostico_od, diagnostico_oi, {tonos}'),
            # La visiometría del optómetra manda sobre el tamizaje virtual: va primero
            'visuales': por_orden('visiometrias', 'diagnostico') + por_orden('visiometrias_virtual', 'concepto'),
            'voces': por_orden('voximetrias_virtual', 'concepto'),
            'scl90': por_orden('scl90', f'interpretacion, num_nulls({_ITEMS_SCL90}) AS sin_responder'),
            'adc': por_orden('"pruebasADC"', ', '.join(['cod_empresa', *_PREGUNTAS_ADC])),
            'laboratorios': por_orden('laboratorios', 'colesterol_total, colesterol_ldl, trigliceridos, glicemia_pre'),
        }
    finally:
        conn.close()
