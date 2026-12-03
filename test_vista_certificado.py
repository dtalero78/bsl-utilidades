"""
Pruebas de la vista del certificado sin pago (vista_certificado.py).
Correr con: python3 -m unittest test_vista_certificado -v
No necesita Flask, red ni base de datos.
"""
import unittest
from urllib.parse import urlparse, parse_qs

import vista_certificado as vc

SECRETO = "secreto-de-prueba"
ID = "orden_1796304252766_7cuos3x4v"
AHORA = 1_800_000_000


class FirmaTests(unittest.TestCase):
    def test_enlace_recien_firmado_es_valido(self):
        exp, firma = vc.firmar(SECRETO, ID, ahora=AHORA)
        self.assertEqual(exp, AHORA + 3600)
        self.assertTrue(vc.verificar(SECRETO, ID, exp, firma, ahora=AHORA))

    def test_sigue_valido_hasta_la_hora(self):
        exp, firma = vc.firmar(SECRETO, ID, ahora=AHORA)
        self.assertTrue(vc.verificar(SECRETO, ID, exp, firma, ahora=AHORA + 3600))

    def test_vence_pasada_la_hora(self):
        exp, firma = vc.firmar(SECRETO, ID, ahora=AHORA)
        self.assertFalse(vc.verificar(SECRETO, ID, exp, firma, ahora=AHORA + 3601))

    def test_la_firma_no_sirve_para_otra_orden(self):
        exp, firma = vc.firmar(SECRETO, ID, ahora=AHORA)
        self.assertFalse(vc.verificar(SECRETO, "orden_otra", exp, firma, ahora=AHORA))

    def test_no_se_puede_alargar_el_vencimiento(self):
        exp, firma = vc.firmar(SECRETO, ID, ahora=AHORA)
        self.assertFalse(vc.verificar(SECRETO, ID, exp + 86400, firma, ahora=AHORA))

    def test_otro_secreto_no_valida(self):
        exp, firma = vc.firmar(SECRETO, ID, ahora=AHORA)
        self.assertFalse(vc.verificar("otro", ID, exp, firma, ahora=AHORA))

    def test_vencimiento_lejano_inventado_se_rechaza(self):
        exp = AHORA + 10 * 86400
        firma = vc._firma(SECRETO, ID, exp)
        self.assertFalse(vc.verificar(SECRETO, ID, exp, firma, ahora=AHORA))

    def test_parametros_faltantes_o_basura(self):
        exp, firma = vc.firmar(SECRETO, ID, ahora=AHORA)
        self.assertFalse(vc.verificar(SECRETO, ID, None, firma, ahora=AHORA))
        self.assertFalse(vc.verificar(SECRETO, ID, exp, None, ahora=AHORA))
        self.assertFalse(vc.verificar(SECRETO, ID, "abc", firma, ahora=AHORA))
        self.assertFalse(vc.verificar(SECRETO, ID, exp, "x" * 64, ahora=AHORA))

    def test_sin_secreto_no_firma(self):
        with self.assertRaises(ValueError):
            vc.firmar("", ID, ahora=AHORA)


class UrlTests(unittest.TestCase):
    def test_url_lleva_id_exp_y_firma_validos(self):
        url = vc.url_vista(SECRETO, ID, ahora=AHORA)
        p = urlparse(url)
        self.assertEqual(p.path, f"/ver-certificado/{ID}")
        q = parse_qs(p.query)
        self.assertNotIn("marca", q)
        self.assertTrue(vc.verificar(SECRETO, ID, q["exp"][0], q["firma"][0], ahora=AHORA))

    def test_url_conserva_la_marca(self):
        q = parse_qs(urlparse(vc.url_vista(SECRETO, ID, marca="ipsVip", ahora=AHORA)).query)
        self.assertEqual(q["marca"], ["ipsVip"])


class DecisionTests(unittest.TestCase):
    """va_a_la_vista usa la misma regla que pinta el sello rojo."""

    def test_sin_pago_va_a_la_vista(self):
        regla = lambda d: (True, "ESTE CERTIFICADO AÚN NO REGISTRA PAGO")
        self.assertTrue(vc.va_a_la_vista({"_id": ID, "pvEstado": ""}, regla))

    def test_pagado_sigue_con_el_pdf(self):
        regla = lambda d: (False, "")
        self.assertFalse(vc.va_a_la_vista({"_id": ID, "pvEstado": "Pagado", "pagado": True}, regla))

    def test_pagada_en_la_fila_va_al_pdf_aunque_la_regla_diga_sin_pago(self):
        # La regla vuelve a consultar el pago; si esa consulta falla, dice "sin pago".
        regla = lambda d: (True, "ESTE CERTIFICADO AÚN NO REGISTRA PAGO")
        self.assertFalse(vc.va_a_la_vista({"_id": ID, "pagado": True, "pvEstado": ""}, regla))
        self.assertFalse(vc.va_a_la_vista({"_id": ID, "pagado": None, "pvEstado": "Pagado"}, regla))

    def test_le_pasa_a_la_regla_los_datos_de_la_orden(self):
        vistos = {}

        def regla(d):
            vistos.update(d)
            return (False, "")

        vc.va_a_la_vista({"_id": ID, "pvEstado": None, "codEmpresa": "SITEL", "tipoExamen": "Ingreso"}, regla)
        self.assertEqual(vistos, {"_id": ID, "pvEstado": "", "codEmpresa": "SITEL", "tipoExamen": "Ingreso"})

    def test_sin_datos_sigue_con_el_pdf(self):
        self.assertFalse(vc.va_a_la_vista(None, lambda d: (True, "")))

    def test_si_la_regla_falla_sigue_con_el_pdf(self):
        def regla(d):
            raise RuntimeError("base caída")
        self.assertFalse(vc.va_a_la_vista({"_id": ID}, regla))


if __name__ == "__main__":
    unittest.main()
