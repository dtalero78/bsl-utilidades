# ============================================================================
# whatsapp_meta_315 — envío por la API de Meta (WhatsApp Cloud API) de lo que
# esta app manda desde la línea 315 (+57 315 336 9631, "Bienestar y Salud
# Laboral"), para cuando el número salga de Twilio.
#
# Interruptor: WHATSAPP_PROVIDER_315 = twilio (por defecto) | meta.
# - Apagado (o cualquier valor que no sea "meta") todo sale por Twilio,
#   exactamente como antes.
# - Encendido, SOLO lo que sale desde la 315 va a Meta. Los tenants con su
#   propio número de Twilio siguen por Twilio.
# - Volver atrás = WHATSAPP_PROVIDER_315=twilio en DigitalOcean (sin código).
#
# Las plantillas se siguen pidiendo por su Content SID de Twilio. El mapa fijo
# PLANTILLAS_META traduce cada SID al nombre de la plantilla en Meta y dice de
# qué variable de Twilio sale cada parámetro. En producción no se le pregunta
# nada a Twilio. Un SID sin mapa, una variable vacía o una credencial que falta
# NO caen a Twilio: devuelven un error claro (la línea ya no estaría ahí).
#
# Variables: META_WA_ACCESS_TOKEN, META_WA_LINEA_315_PHONE_ID.
# Mismo patrón que BODYTECH-CONSULTA (whatsapp-meta.helper/.service).
# ============================================================================

import json
import os
import re
import time

GRAPH_VERSION = "v21.0"
TIMEOUT_S = 15
MAX_INTENTOS = 3

# La línea 315, solo dígitos.
NUMEROS_315 = {"573153369631", "3153369631"}

# SID de Twilio → plantilla de Meta.
# plan: números de variable de Twilio ("1", "2"…) en el orden de Meta;
# header = la URL del documento del encabezado.
PLANTILLAS_META = {
    # Certificado médico en PDF (TWILIO_TEMPLATE_CERTIFICADO_PDF).
    # Twilio: {{1}} paciente, {{2}} cédula, {{3}} link del PDF (media).
    "HX1f578891413df18b85d5974ad447287e": {
        "nombre": "certificado_pdf_media_hx1f578891413df18b85d5974ad447287e",
        "idioma": "es",
        "categoria": "UTILITY",
        "variable_entorno": "TWILIO_TEMPLATE_CERTIFICADO_PDF",
        "encabezado": "document",
        "plan": {"body": ["1", "2"], "header": ["3"], "buttons": []},
    },
}


class MetaError(Exception):
    """Error al armar o mandar el mensaje: se devuelve en vez de mandar algo roto."""


def _solo_digitos(valor):
    return re.sub(r"\D", "", str(valor or ""))


def es_linea_315(from_number):
    """¿Este remitente es la 315? Acepta 'whatsapp:+57…', '+57…' o solo dígitos."""
    return _solo_digitos(from_number) in NUMEROS_315


def meta_encendido(env=None):
    env = os.environ if env is None else env
    return (env.get("WHATSAPP_PROVIDER_315") or "").strip().lower() == "meta"


def proveedor_para_envio(from_number, env=None):
    """'meta' solo si el remitente es la 315 Y el interruptor está en meta."""
    return "meta" if meta_encendido(env) and es_linea_315(from_number) else "twilio"


def config_meta(env=None):
    """(phone_id, token) o MetaError con las variables que faltan."""
    env = os.environ if env is None else env
    phone_id = (env.get("META_WA_LINEA_315_PHONE_ID") or "").strip()
    token = (env.get("META_WA_ACCESS_TOKEN") or "").strip()
    faltan = [n for n, v in (("META_WA_LINEA_315_PHONE_ID", phone_id), ("META_WA_ACCESS_TOKEN", token)) if not v]
    if faltan:
        raise MetaError("META_NO_CONFIGURADO: falta " + ", ".join(faltan))
    return phone_id, token


def telefono_para_meta(to_number):
    """'whatsapp:+573001234567' → '573001234567' (Meta quiere solo dígitos)."""
    return _solo_digitos(to_number)


def payload_plantilla(to_number, content_sid, variables, nombre_documento=None):
    """Cuerpo de POST /{phone_id}/messages para la plantilla de Meta que corresponde al SID."""
    plantilla = PLANTILLAS_META.get(content_sid)
    if not plantilla:
        raise MetaError(f"META_PLANTILLA_SIN_MAPEO: la plantilla {content_sid} no está en whatsapp_meta_315.PLANTILLAS_META")

    def valor(n):
        v = (variables or {}).get(n)
        if v is None or str(v).strip() == "":
            raise MetaError(f"META_PLANTILLA_INCOMPLETA: a {plantilla['nombre']} le falta la variable {{{{{n}}}}} (o llegó vacía)")
        return str(v)

    componentes = []
    plan = plantilla["plan"]
    if plan["header"]:
        tipo = (plantilla.get("encabezado") or "").lower()
        if tipo not in ("image", "document", "video"):
            raise MetaError(f"encabezado '{tipo}' de {plantilla['nombre']} no soportado")
        medio = {"link": valor(plan["header"][0])}
        if tipo == "document" and nombre_documento:
            medio["filename"] = nombre_documento
        componentes.append({"type": "header", "parameters": [{"type": tipo, tipo: medio}]})
    if plan["body"]:
        componentes.append({"type": "body", "parameters": [{"type": "text", "text": valor(n)} for n in plan["body"]]})
    for i, vars_boton in enumerate(plan["buttons"]):
        if vars_boton:
            componentes.append({
                "type": "button", "sub_type": "url", "index": str(i),
                "parameters": [{"type": "text", "text": valor(vars_boton[0])}],
            })

    template = {"name": plantilla["nombre"], "language": {"code": plantilla["idioma"]}}
    if componentes:
        template["components"] = componentes
    return {
        "messaging_product": "whatsapp",
        "to": telefono_para_meta(to_number),
        "type": "template",
        "template": template,
    }


def payload_texto(to_number, texto):
    """Texto libre (solo se entrega dentro de la ventana de 24 h, igual que en Twilio)."""
    return {"messaging_product": "whatsapp", "to": telefono_para_meta(to_number), "type": "text", "text": {"body": texto}}


def es_reintentable(status, codigo_meta):
    """Sí ante límites y caídas de Meta (429/5xx y sus códigos de throttling); no ante errores de datos."""
    if status is None:
        return False
    if status == 429 or status >= 500:
        return True
    return codigo_meta in (4, 80007, 130429, 131016)


def _post_requests(url, headers, cuerpo, timeout):
    import requests
    return requests.post(url, headers=headers, data=json.dumps(cuerpo), timeout=timeout)


def enviar(cuerpo, env=None, post=None, esperar=time.sleep):
    """
    Manda el cuerpo a Meta. Devuelve el id del mensaje ('wamid.…').
    Lanza MetaError si falta config o si Meta lo rechaza. Sin respaldo por Twilio.
    `post` y `esperar` se inyectan en las pruebas (sin red).
    """
    phone_id, token = config_meta(env)
    post = post or _post_requests
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{phone_id}/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    for intento in range(1, MAX_INTENTOS + 1):
        try:
            res = post(url, headers, cuerpo, TIMEOUT_S)
        except Exception as e:
            # Un timeout o corte no dice si Meta lo aceptó: no se reintenta, para no duplicar.
            raise MetaError(f"Error de red con Meta: {e}")
        try:
            data = res.json()
        except Exception:
            data = {}
        if not isinstance(data, dict):
            data = {}
        if 200 <= res.status_code < 300:
            # Sin id → None (no ""): sid_twilio tiene índice único y "" chocaría.
            mensajes = data.get("messages") or [{}]
            return (mensajes[0] or {}).get("id") or None
        err = data.get("error") or {}
        codigo = err.get("code") if isinstance(err.get("code"), int) else None
        detalle = (err.get("error_data") or {}).get("details") or err.get("message") or f"HTTP {res.status_code}"
        error = f"Error {codigo if codigo is not None else res.status_code}: {detalle}"
        if es_reintentable(res.status_code, codigo) and intento < MAX_INTENTOS:
            espera = 2 ** intento
            print(f"⚠️  [Meta WA 315] Intento {intento} falló ({error}), reintento en {espera}s")
            esperar(espera)
            continue
        raise MetaError(error)
    raise MetaError("Meta no aceptó el mensaje")  # no se alcanza


def enviar_plantilla(to_number, content_sid, variables, nombre_documento=None, env=None, post=None, esperar=time.sleep):
    """Arma y manda una plantilla por Meta. Devuelve el id de Meta; lanza MetaError si algo falla."""
    try:
        cuerpo = payload_plantilla(to_number, content_sid, variables, nombre_documento)
        print(f"📱 [Meta WA 315] Enviando {PLANTILLAS_META[content_sid]['nombre']} ({content_sid}) a {cuerpo['to']}")
        id_meta = enviar(cuerpo, env=env, post=post, esperar=esperar)
        print(f"✅ [Meta WA 315] Enviado — id: {id_meta}")
        return id_meta
    except MetaError as e:
        print(f"❌ [Meta WA 315] {e}. No se manda por Twilio.")
        raise


def enviar_texto(to_number, texto, env=None, post=None, esperar=time.sleep):
    try:
        id_meta = enviar(payload_texto(to_number, texto), env=env, post=post, esperar=esperar)
        print(f"✅ [Meta WA 315] Texto enviado — id: {id_meta}")
        return id_meta
    except MetaError as e:
        print(f"❌ [Meta WA 315] {e}. No se manda por Twilio.")
        raise
