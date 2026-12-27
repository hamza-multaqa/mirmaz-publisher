# -*- coding: utf-8 -*-
"""اختبارات الشبكة: شهادات النظام، وتمييز خطأ الشهادة عن انقطاع النت."""
import os
import ssl
import sys
import tempfile
import unittest
from urllib.error import URLError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())

from app import tls  # noqa: E402
from app.bot_api import BotAPI, BotAPIError, NetworkError, TlsError, ar_error  # noqa: E402


class TrustTest(unittest.TestCase):
    def test_enable_system_trust_runs(self):
        ok = tls.enable_system_trust()
        self.assertIsInstance(ok, bool)
        self.assertTrue(tls.enable_system_trust())      # النداء الثاني آمن

    def test_default_context_still_verifies(self):
        ctx = ssl.create_default_context()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)


class ErrorMessageTest(unittest.TestCase):
    def test_certificate_error_is_not_reported_as_no_internet(self):
        exc = URLError(ssl.SSLCertVerificationError("certificate verify failed"))
        msg = ar_error(exc)
        self.assertIn("شهادة", msg)
        self.assertIn("حماية", msg)
        self.assertNotIn("ما وصلنا لتليكرام", msg)

    def test_certificate_error_detected_by_text(self):
        exc = NetworkError("CERTIFICATE_VERIFY_FAILED: self-signed certificate in chain")
        self.assertIn("شهادة", ar_error(exc))

    def test_plain_network_error_keeps_network_message(self):
        exc = NetworkError("timed out")
        msg = ar_error(exc)
        self.assertIn("ما وصلنا لتليكرام", msg)
        self.assertNotIn("شهادة", msg)

    def test_tls_error_is_a_network_error(self):
        self.assertTrue(issubclass(TlsError, NetworkError))


class LiveTlsTest(unittest.TestCase):
    """اتصال حقيقي: لازم يمر بلا خطأ شهادة (توكن غلط = 401، يعني TLS نجح)."""

    def test_telegram_handshake_works(self):
        tls.enable_system_trust()
        api = BotAPI("123456:not-a-real-token")
        with self.assertRaises(BotAPIError) as ctx:
            api.get_me()
        self.assertEqual(ctx.exception.code, 401)


if __name__ == "__main__":
    unittest.main(verbosity=2)
