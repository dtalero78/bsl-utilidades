"""
Acceso al informe de condiciones de salud: solo el personal de BSL, con la misma cuenta de la plataforma.

Aquí no se guarda ninguna contraseña: se le pregunta a BSL-PLATAFORMA2 (POST /api/auth/login) y, si la cuenta es
de BSL y no es de una empresa cliente, queda una sesión de 8 horas. La historia clínica ocupacional es reservada
(Res. 1843/2025, art. 31), así que toda ruta del informe lleva @requiere_personal.
"""
import logging
import os
import threading
import time
from functools import wraps

import requests
from flask import Blueprint, jsonify, redirect, render_template, request, session

import informe_datos

logger = logging.getLogger(__name__)
acceso_bp = Blueprint('informe_acceso', __name__)

URL_PLATAFORMA = os.getenv('BSL_PLATAFORMA_URL', 'https://bsl-plataforma.com').rstrip('/')
DURACION = 8 * 3600
# Los mismos dos roles que ven la vigilancia por empresa en la plataforma (src/routes/vigilancia-sistemas.js)
ROLES_PERSONAL = {'admin', 'empleado'}
# Fallos permitidos en la ventana: por correo desde una misma conexión, por conexión y por correo en total.
# El primero evita que alguien bloquee la cuenta de otra persona con pocos intentos desde otro lugar.
LIMITES, VENTANA = {'par': 8, 'ip': 30, 'email': 60}, 15 * 60
_fallos = {}
_candado = threading.Lock()


def usuario_actual():
    u = session.get('informe_usuario')
    if not u or u.get('vence', 0) < time.time():
        return None
    return u


def requiere_personal(f):
    @wraps(f)
    def envuelta(*args, **kwargs):
        if not usuario_actual():
            if request.path.startswith('/api/'):
                return jsonify({'success': False, 'error': 'Tu sesión terminó. Vuelve a entrar.', 'login': True}), 401
            return redirect('/informes/entrar')
        return f(*args, **kwargs)
    return envuelta


def _motivo_cuenta(c):
    if c.get('estado') != 'aprobado' or c.get('rol') not in ROLES_PERSONAL:
        return 'Tu cuenta ya no tiene acceso a esta información.'
    if c.get('solo_revisar') or c.get('cuota_ordenes'):
        return 'Tu cuenta solo ve una parte de las órdenes, así que no puede abrir información de toda una empresa.'
    return None


def requiere_admin(f):
    """Para lo que trae a los trabajadores de todas las empresas: solo administradores sin límites, según su cuenta de hoy."""
    @wraps(f)
    @requiere_personal
    def envuelta(*args, **kwargs):
        c = informe_datos.cuenta(usuario_actual()['id'])
        motivo = _motivo_cuenta(c) or (None if c['rol'] == 'admin' else 'Esta página es solo para administradores.')
        return (jsonify({'success': False, 'error': motivo}), 403) if motivo else f(*args, **kwargs)
    return envuelta


def negar_empresa(cod_empresa):
    """Motivo por el que quien está dentro no puede ver esa empresa, o None. Las mismas restricciones de la plataforma:
    una cuenta con cuota o rango de fechas ve solo una parte, y este informe sería de toda la empresa."""
    c = informe_datos.cuenta(usuario_actual()['id'])
    motivo = _motivo_cuenta(c)
    if motivo:
        return motivo
    excluidas = {str(e or '').strip().upper() for e in c.get('empresas_excluidas') or []}
    if c['rol'] == 'empleado' and cod_empresa.strip().upper() in excluidas:
        return 'No tienes acceso a esta empresa.'
    return None


def _claves_fallo(email):
    # DigitalOcean pone la dirección real en este encabezado; X-Forwarded-For lo puede escribir cualquiera
    ip = request.headers.get('do-connecting-ip') or request.remote_addr or ''
    return [('par', f'{email}|{ip}'), ('ip', ip), ('email', email)]


def _bloqueado(email):
    limite = time.time() - VENTANA
    with _candado:
        for clave in list(_fallos):
            _fallos[clave] = [t for t in _fallos[clave] if t > limite]
            if not _fallos[clave]:
                del _fallos[clave]
        return any(len(_fallos.get(c, ())) >= LIMITES[c[0]] for c in _claves_fallo(email))


@acceso_bp.route('/informes/entrar', methods=['GET'])
def pagina_entrar():
    if usuario_actual():
        return redirect('/informes.html')
    return render_template('informe_entrar.html')


@acceso_bp.route('/api/informes/entrar', methods=['POST'])
def entrar():
    datos = request.get_json(silent=True) or {}
    email = str(datos.get('email') or '').strip().lower()
    clave = str(datos.get('password') or '')
    if not email or not clave:
        return jsonify({'success': False, 'error': 'Escribe tu correo y tu contraseña.'}), 400
    if _bloqueado(email):
        return jsonify({'success': False, 'error': 'Demasiados intentos. Espera 15 minutos.'}), 429
    try:
        r = requests.post(f'{URL_PLATAFORMA}/api/auth/login', json={'email': email, 'password': clave},
                          headers={'X-Tenant-Id': 'bsl'}, timeout=15, allow_redirects=False)
        cuerpo = r.json()
    except (requests.RequestException, ValueError) as e:
        logger.error(f'Informe: la plataforma no respondió el inicio de sesión ({type(e).__name__})')
        return jsonify({'success': False, 'error': 'No pudimos verificar tu cuenta. Intenta de nuevo en un momento.'}), 502
    if r.status_code != 200 or not cuerpo.get('success'):
        if r.status_code >= 500:
            return jsonify({'success': False, 'error': 'No pudimos verificar tu cuenta. Intenta de nuevo en un momento.'}), 502
        with _candado:
            for clave in _claves_fallo(email):
                _fallos.setdefault(clave, []).append(time.time())
        return jsonify({'success': False, 'error': cuerpo.get('message') or 'Correo o contraseña incorrectos.'}), 401
    u = cuerpo.get('usuario') or {}
    limitada = u.get('soloRevisar') or u.get('verDesde') or u.get('verHasta')
    if u.get('tenant_id') != 'bsl' or u.get('rol') not in ROLES_PERSONAL or limitada:
        logger.warning(f"Informe: acceso negado a una cuenta con rol {u.get('rol')}")
        return jsonify({'success': False, 'error': 'Tu cuenta no tiene acceso a este informe. Es solo para el personal de BSL.'}), 403
    with _candado:
        _fallos.pop(_claves_fallo(email)[0], None)
    session['informe_usuario'] = {'id': u.get('id'), 'nombre': u.get('nombreCompleto') or email, 'vence': time.time() + DURACION}
    return jsonify({'success': True})


@acceso_bp.route('/api/informes/salir', methods=['POST'])
def salir():
    session.pop('informe_usuario', None)
    return jsonify({'success': True})
