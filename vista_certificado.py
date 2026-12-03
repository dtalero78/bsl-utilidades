"""
Vista del certificado sin pago (Daniel, 3-dic-2026).

Cuando la orden NO registra pago, el paciente (o la empresa) ya no descarga un PDF: se le
abre la vista del certificado en una pestaña, con el mismo sello rojo que llevaba el PDF.
Algunos celulares no lograban bajar el archivo y la gente quedaba sin nada. Cuando la orden
está pagada, el flujo de siempre no cambia: la página de espera genera y descarga el PDF.

La vista es la misma página que Puppeteer convierte en PDF (/preview-certificado-html), así
que se ve exactamente igual. Se sirve en /ver-certificado/<id> con un enlace firmado que
vence en 1 hora (Daniel eligió 1 hora): pasada la hora, el paciente vuelve a abrir el link
de su certificado y se le genera otro.

Este módulo es puro (solo librería estándar) para poder probarlo sin levantar Flask.
"""
import hashlib
import hmac
import time
from urllib.parse import quote, urlencode

VIGENCIA_SEGUNDOS = 3600  # 1 hora

# Clave derivada: la firma de la vista no usa el secreto de Flask pelado (una clave, un uso).
_PROPOSITO = b"vista-certificado-sin-pago:v1"


def _clave(secreto):
    if not secreto:
        raise ValueError("Falta el secreto para firmar la vista del certificado")
    if isinstance(secreto, str):
        secreto = secreto.encode()
    return hmac.new(secreto, _PROPOSITO, hashlib.sha256).digest()


def _firma(secreto, wix_id, exp):
    mensaje = f"{wix_id}|{exp}".encode()
    return hmac.new(_clave(secreto), mensaje, hashlib.sha256).hexdigest()


def firmar(secreto, wix_id, ahora=None):
    """Devuelve (exp, firma) para un enlace que vence en VIGENCIA_SEGUNDOS."""
    ahora = int(time.time() if ahora is None else ahora)
    exp = ahora + VIGENCIA_SEGUNDOS
    return exp, _firma(secreto, wix_id, exp)


def verificar(secreto, wix_id, exp, firma, ahora=None):
    """True solo si la firma corresponde a ESTE id y todavía no venció."""
    if not wix_id or not exp or not firma:
        return False
    try:
        exp = int(exp)
    except (TypeError, ValueError):
        return False
    ahora = int(time.time() if ahora is None else ahora)
    if exp < ahora:
        return False
    # Un exp más lejano que la vigencia no lo pudo emitir este servidor.
    if exp > ahora + VIGENCIA_SEGUNDOS + 60:
        return False
    esperada = _firma(secreto, wix_id, exp)
    return hmac.compare_digest(esperada, str(firma))


def url_vista(secreto, wix_id, marca=None, ahora=None):
    """Ruta relativa a la vista firmada. Conserva ?marca= si la pidieron."""
    exp, firma = firmar(secreto, wix_id, ahora=ahora)
    params = {"exp": exp, "firma": firma}
    if marca:
        params["marca"] = marca
    return f"/ver-certificado/{quote(str(wix_id), safe='')}?{urlencode(params)}"


def va_a_la_vista(datos_hc, mostrar_sin_soporte):
    """
    Decide si esta orden se muestra como vista (sin pago) en vez de descargar el PDF.

    `mostrar_sin_soporte` es la MISMA función que decide el sello rojo al dibujar el
    certificado (determinar_mostrar_sin_soporte): así la vista sale solo cuando el
    certificado de verdad lleva el sello, y no se pueden desincronizar.

    Falla hacia el PDF: sin datos o ante cualquier error, se sigue el flujo de siempre
    (el PDF igual lleva el sello rojo si no hay pago, así que nada se filtra).
    """
    if not datos_hc:
        return False
    # Pagada según la fila que ya tenemos en la mano: PDF, sin preguntar más. La regla del
    # sello hace otra consulta de pago que, si falla, cuenta como "no pagado"; sin este
    # atajo, una orden pagada podría terminar en la vista por una falla de la base.
    if datos_hc.get("pagado") is True or datos_hc.get("pvEstado") == "Pagado":
        return False
    try:
        mostrar, _texto = mostrar_sin_soporte({
            "_id": datos_hc.get("_id"),
            "pvEstado": datos_hc.get("pvEstado") or "",
            "codEmpresa": datos_hc.get("codEmpresa") or "",
            "tipoExamen": datos_hc.get("tipoExamen") or "",
        })
        return bool(mostrar)
    except Exception as e:  # noqa: BLE001 — cualquier falla cae al PDF
        print(f"⚠️ No se pudo decidir vista/PDF ({e}) — se sigue con el PDF")
        return False
