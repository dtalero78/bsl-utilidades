"""
Pruebas offline (sin red, sin token real) del envío por Meta de la línea 315.
Correr: python3 -m unittest discover -s tests
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import whatsapp_meta_315 as meta  # noqa: E402

SID_CERT = "HX1f578891413df18b85d5974ad447287e"
ENV_OK = {
    "WHATSAPP_PROVIDER_315": "meta",
    "META_WA_ACCESS_TOKEN": "token-de-prueba",
    "META_WA_LINEA_315_PHONE_ID": "111222333",
}


class Respuesta:
    def __init__(self, status, data):
        self.status_code = status
        self._data = data

    def json(self):
        return self._data


class Interruptor(unittest.TestCase):
    def test_por_defecto_twilio(self):
        self.assertEqual(meta.proveedor_para_envio("whatsapp:+573153369631", {}), "twilio")

    def test_valores_que_no_son_meta(self):
        for v in ("twilio", "", "Twilio", "metaa", "1"):
            self.assertEqual(meta.proveedor_para_envio("whatsapp:+573153369631", {"WHATSAPP_PROVIDER_315": v}), "twilio")

    def test_meta_solo_para_la_315(self):
        env = {"WHATSAPP_PROVIDER_315": " META "}
        self.assertEqual(meta.proveedor_para_envio("whatsapp:+573153369631", env), "meta")
        self.assertEqual(meta.proveedor_para_envio("+57 315 336 9631", env), "meta")
        self.assertEqual(meta.proveedor_para_envio("whatsapp:+573008021701", env), "twilio")
        self.assertEqual(meta.proveedor_para_envio("whatsapp:+16016284820", env), "twilio")
        self.assertEqual(meta.proveedor_para_envio(None, env), "twilio")


class Payload(unittest.TestCase):
    def test_certificado_pdf(self):
        cuerpo = meta.payload_plantilla(
            "whatsapp:+573001234567", SID_CERT,
            {"1": "Ana Pérez", "2": "1012345678", "3": "https://x.app/certificado-whatsapp-media/cert_wa_1.pdf"},
            nombre_documento="Certificado_1012345678.pdf",
        )
        self.assertEqual(cuerpo, {
            "messaging_product": "whatsapp",
            "to": "573001234567",
            "type": "template",
            "template": {
                "name": "certificado_pdf_media_hx1f578891413df18b85d5974ad447287e",
                "language": {"code": "es"},
                "components": [
                    {"type": "header", "parameters": [{"type": "document", "document": {
                        "link": "https://x.app/certificado-whatsapp-media/cert_wa_1.pdf",
                        "filename": "Certificado_1012345678.pdf"}}]},
                    {"type": "body", "parameters": [
                        {"type": "text", "text": "Ana Pérez"},
                        {"type": "text", "text": "1012345678"}]},
                ],
            },
        })

    def test_sid_sin_mapa(self):
        with self.assertRaises(meta.MetaError) as e:
            meta.payload_plantilla("573001234567", "HXnoexiste", {"1": "a"})
        self.assertIn("SIN_MAPEO", str(e.exception))

    def test_variable_vacia(self):
        with self.assertRaises(meta.MetaError) as e:
            meta.payload_plantilla("573001234567", SID_CERT, {"1": "Ana", "2": "  ", "3": "https://x/y.pdf"})
        self.assertIn("{{2}}", str(e.exception))

    def test_texto(self):
        self.assertEqual(meta.payload_texto("+57 300 123 4567", "hola"), {
            "messaging_product": "whatsapp", "to": "573001234567", "type": "text", "text": {"body": "hola"}})

    def test_mapa_cubre_sid_por_defecto(self):
        self.assertIn(SID_CERT, meta.PLANTILLAS_META)


class Envio(unittest.TestCase):
    def setUp(self):
        self.llamadas = []
        self.esperas = []

    def post_con(self, respuestas):
        def post(url, headers, cuerpo, timeout):
            self.llamadas.append((url, headers, cuerpo, timeout))
            r = respuestas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return post

    def test_envio_ok(self):
        post = self.post_con([Respuesta(200, {"messages": [{"id": "wamid.ABC"}]})])
        id_meta = meta.enviar_plantilla("whatsapp:+573001234567", SID_CERT,
                                        {"1": "Ana", "2": "1", "3": "https://x/y.pdf"}, env=ENV_OK, post=post)
        self.assertEqual(id_meta, "wamid.ABC")
        url, headers, cuerpo, timeout = self.llamadas[0]
        self.assertEqual(url, "https://graph.facebook.com/v21.0/111222333/messages")
        self.assertEqual(headers["Authorization"], "Bearer token-de-prueba")
        self.assertEqual(timeout, 15)
        self.assertEqual(cuerpo["to"], "573001234567")

    def test_falta_config_no_llama_a_nadie(self):
        post = self.post_con([])
        with self.assertRaises(meta.MetaError) as e:
            meta.enviar_plantilla("573001234567", SID_CERT, {"1": "Ana", "2": "1", "3": "https://x/y.pdf"},
                                  env={"WHATSAPP_PROVIDER_315": "meta"}, post=post)
        self.assertIn("META_WA_LINEA_315_PHONE_ID", str(e.exception))
        self.assertIn("META_WA_ACCESS_TOKEN", str(e.exception))
        self.assertEqual(self.llamadas, [])

    def test_reintenta_429_y_5xx(self):
        post = self.post_con([
            Respuesta(429, {"error": {"code": 130429, "message": "rate"}}),
            Respuesta(503, {}),
            Respuesta(200, {"messages": [{"id": "wamid.OK"}]}),
        ])
        id_meta = meta.enviar_texto("573001234567", "hola", env=ENV_OK, post=post, esperar=self.esperas.append)
        self.assertEqual(id_meta, "wamid.OK")
        self.assertEqual(len(self.llamadas), 3)
        self.assertEqual(self.esperas, [2, 4])

    def test_no_reintenta_error_de_datos(self):
        post = self.post_con([Respuesta(400, {"error": {"code": 132001, "message": "Template name does not exist"}})])
        with self.assertRaises(meta.MetaError) as e:
            meta.enviar_texto("573001234567", "hola", env=ENV_OK, post=post, esperar=self.esperas.append)
        self.assertIn("132001", str(e.exception))
        self.assertEqual(len(self.llamadas), 1)

    def test_rinde_tras_3_intentos(self):
        post = self.post_con([Respuesta(500, {})] * 3)
        with self.assertRaises(meta.MetaError):
            meta.enviar_texto("573001234567", "hola", env=ENV_OK, post=post, esperar=self.esperas.append)
        self.assertEqual(len(self.llamadas), 3)

    def test_error_de_red_no_reintenta(self):
        post = self.post_con([TimeoutError("timed out")])
        with self.assertRaises(meta.MetaError):
            meta.enviar_texto("573001234567", "hola", env=ENV_OK, post=post, esperar=self.esperas.append)
        self.assertEqual(len(self.llamadas), 1)


class Cableado(unittest.TestCase):
    """El certificado decide el proveedor por el remitente (sin importar la app entera: necesita Flask y la BD)."""

    def test_certificado_usa_el_interruptor(self):
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        src = open(os.path.join(raiz, "descargar_bsl.py"), encoding="utf-8").read()
        self.assertIn("whatsapp_meta_315.proveedor_para_envio(twilio_whatsapp_from)", src)
        self.assertIn("whatsapp_meta_315.enviar_plantilla(", src)


if __name__ == "__main__":
    unittest.main()
