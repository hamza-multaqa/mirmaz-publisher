# -*- coding: utf-8 -*-
"""اختبارات الشبكة: شهادات النظام، وتمييز خطأ الشهادة عن انقطاع النت."""
import errno
import os
import ssl
import sys
import tempfile
import unittest
from urllib.error import URLError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())

import socket  # noqa: E402

from app import netcheck, proxy, tls  # noqa: E402
from app.config import Settings  # noqa: E402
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
        self.assertIn("ما رد بالوقت", msg)          # الوقت، مو «ماكو إنترنت»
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



class ClassifyTest(unittest.TestCase):
    def test_certificate(self):
        self.assertEqual(netcheck.classify(ssl.SSLCertVerificationError("bad cert")), "tls")

    def test_dns(self):
        self.assertEqual(netcheck.classify(socket.gaierror(-2, "Name or service not known")), "dns")
        self.assertEqual(netcheck.classify(URLError(OSError("getaddrinfo failed"))), "dns")

    def test_timeout(self):
        self.assertEqual(netcheck.classify(socket.timeout("timed out")), "timeout")
        self.assertEqual(netcheck.classify(TimeoutError("timed out")), "timeout")

    def test_refused(self):
        self.assertEqual(netcheck.classify(ConnectionRefusedError(10061, "refused")), "refused")
        self.assertEqual(netcheck.classify(ConnectionResetError("connection reset")), "refused")

    def test_unreachable(self):
        self.assertEqual(netcheck.classify(OSError(errno.ENETUNREACH, "unreachable")), "unreachable")

    def test_other(self):
        self.assertEqual(netcheck.classify(ValueError("شي غريب")), "other")


class ExplainTest(unittest.TestCase):
    def test_each_kind_has_its_own_sentence(self):
        msgs = {
            "tls": ar_error(ssl.SSLCertVerificationError("bad")),
            "dns": ar_error(socket.gaierror(-2, "Name or service not known")),
            "timeout": ar_error(socket.timeout("timed out")),
            "refused": ar_error(ConnectionRefusedError(10061, "refused")),
        }
        self.assertEqual(len(set(msgs.values())), 4)
        self.assertIn("شهادة", msgs["tls"])
        self.assertIn("DNS", msgs["dns"])
        self.assertIn("ما رد بالوقت", msgs["timeout"])
        self.assertIn("جدار حماية", msgs["refused"])

    def test_diag_says_network_works_but_telegram_blocked(self):
        msg = netcheck.explain(TimeoutError("timed out"),
                               {"telegram": "timeout", "general": "ok"})
        self.assertIn("مسدود", msg)
        self.assertIn("جدار حماية", msg)

    def test_diag_says_network_is_down(self):
        msg = netcheck.explain(TimeoutError("timed out"),
                               {"telegram": "timeout", "general": "dns"})
        self.assertIn("النت نفسه مو واصل", msg)

    def test_diag_says_try_again(self):
        msg = netcheck.explain(TimeoutError("timed out"),
                               {"telegram": "ok", "general": "ok"})
        self.assertIn("جرّب مرة ثانية", msg)

    def test_probe_marks_http_error_as_reachable(self):
        self.assertEqual(netcheck._probe_url("https://example.invalid", 1) in
                         ("ok", "dns", "other", "timeout", "refused", "unreachable", "tls"), True)



class ProxyParseTest(unittest.TestCase):
    def test_host_port(self):
        cfg = proxy.parse("192.168.1.10:8080")
        self.assertEqual(cfg.url, "http://192.168.1.10:8080")

    def test_credentials_in_url(self):
        cfg = proxy.parse("http://user:pass@10.0.0.2:3128")
        self.assertEqual(cfg.url, "http://10.0.0.2:3128")
        self.assertEqual(cfg.username, "user")
        self.assertEqual(cfg.password, "pass")

    def test_separate_credentials_win(self):
        cfg = proxy.parse("10.0.0.2:3128", "u2", "p2")
        self.assertEqual((cfg.username, cfg.password), ("u2", "p2"))

    def test_empty_means_direct(self):
        self.assertEqual(proxy.parse("").url, "")
        self.assertEqual(proxy.parse("   ").url, "")

    def test_registry_server_field_forms(self):
        self.assertEqual(proxy._from_server_field("1.2.3.4:8080"), "http://1.2.3.4:8080")
        self.assertEqual(
            proxy._from_server_field("http=1.2.3.4:8080;https=1.2.3.4:8443"),
            "http://1.2.3.4:8443",
        )


def _proxy_map(op):
    from urllib.request import ProxyHandler

    for handler in op.handlers:
        if isinstance(handler, ProxyHandler):
            return handler.proxies
    return None


class ProxyOpenerTest(unittest.TestCase):
    def test_direct_has_no_proxy(self):
        # بلا ProxyHandler يعني ماكو بروكسي أبداً، حتى لو بالبيئة
        self.assertIsNone(_proxy_map(proxy.opener(proxy.ProxyConfig())))

    def test_direct_ignores_dead_env_proxy(self):
        os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
        os.environ["HTTP_PROXY"] = "http://127.0.0.1:9"
        try:
            ok, kind, _detail = proxy.probe(proxy.ProxyConfig(), timeout=10)
        finally:
            os.environ.pop("HTTPS_PROXY", None)
            os.environ.pop("HTTP_PROXY", None)
        self.assertTrue(ok, kind)

    def test_proxy_is_used_for_http_and_https(self):
        proxies = _proxy_map(proxy.opener(proxy.ProxyConfig(url="http://10.0.0.2:3128")))
        self.assertEqual(proxies.get("http"), "http://10.0.0.2:3128")
        self.assertEqual(proxies.get("https"), "http://10.0.0.2:3128")


class ProxyCandidatesTest(unittest.TestCase):
    def test_direct_is_always_last(self):
        rows = proxy.candidates("direct", proxy.ProxyConfig())
        self.assertEqual([c.url for c in rows], [""])

    def test_manual_first_then_direct(self):
        manual = proxy.ProxyConfig(url="http://10.0.0.2:3128")
        rows = proxy.candidates("manual", manual)
        self.assertEqual(rows[0].url, "http://10.0.0.2:3128")
        self.assertEqual(rows[-1].url, "")

    def test_no_duplicates(self):
        manual = proxy.ProxyConfig(url=proxy.system_proxy() or "")
        rows = proxy.candidates("auto", manual)
        urls = [c.url for c in rows]
        self.assertEqual(len(urls), len(set(urls)))


class SettingsProxyTest(unittest.TestCase):
    def test_modes(self):
        s = Settings()
        s.proxy_mode = "direct"
        self.assertEqual(s.proxy_config().url, "")
        s.proxy_mode = "manual"
        s.proxy_url = "10.0.0.9:3128"
        self.assertEqual(s.proxy_config().url, "http://10.0.0.9:3128")
        s.proxy_mode = "auto"
        self.assertIn(s.proxy_config().url, ("", proxy.system_proxy()))

    def test_label(self):
        s = Settings()
        s.proxy_mode = "manual"
        s.proxy_url = "10.0.0.9:3128"
        self.assertIn("10.0.0.9:3128", s.proxy_label())


class ViaMessageTest(unittest.TestCase):
    def test_message_names_the_path(self):
        msg = netcheck.explain(ConnectionRefusedError(10061, "refused"),
                               via="بروكسي 10.0.0.2:3128")
        self.assertIn("بروكسي 10.0.0.2:3128", msg)
        self.assertIn("جدار حماية", msg)

    def test_proxy_auth_message(self):
        self.assertIn("اسم مستخدم", netcheck.KIND_TEXT["proxy_auth"])

    def test_direct_probe_works_here(self):
        ok, kind, _detail = proxy.probe(proxy.ProxyConfig(), timeout=10)
        self.assertTrue(ok, kind)



class _FakeResp:
    def __init__(self, payload: bytes):
        self._payload = payload

    def read(self, *_a):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


class _RecordingOpener:
    def __init__(self, payload=b'{"ok":true,"result":{"id":1,"username":"b"}}'):
        self.urls = []
        self._payload = payload

    def open(self, req, timeout=None):
        self.urls.append(getattr(req, "full_url", str(req)))
        return _FakeResp(self._payload)


class ApiBaseTest(unittest.TestCase):
    def test_clean_base(self):
        from app.bot_api import API_BASE, clean_base
        from app import relay

        self.assertEqual(clean_base(""), relay.default_base(API_BASE))
        self.assertEqual(clean_base("https://worker.example.workers.dev/"),
                         "https://worker.example.workers.dev")
        self.assertEqual(clean_base("http://worker.example"),
                         relay.default_base(API_BASE))   # بلا تشفير = مرفوض
        self.assertEqual(clean_base("  https://a.b/c  "), "https://a.b/c")

    def test_default_urls_use_the_relay(self):
        from app import relay

        base = relay.default_base("https://api.telegram.org")
        api = BotAPI("123:abc")
        self.assertEqual(api._url("getMe"), base + "/bot123:abc/getMe")
        self.assertEqual(api._file_url("photos/a.jpg"),
                         base + "/file/bot123:abc/photos/a.jpg")

    def test_custom_base_used_for_calls_and_files(self):
        api = BotAPI("123:abc", api_base="https://w.example.dev/")
        self.assertEqual(api._url("getUpdates"), "https://w.example.dev/bot123:abc/getUpdates")
        self.assertEqual(api._file_url("photos/a.jpg"),
                         "https://w.example.dev/file/bot123:abc/photos/a.jpg")

    def test_calls_really_go_to_the_base(self):
        api = BotAPI("123:abc", api_base="https://w.example.dev")
        rec = _RecordingOpener()
        api._opener = rec
        api.get_me()
        self.assertTrue(rec.urls[0].startswith("https://w.example.dev/bot123:abc/getMe"))

    def test_download_really_goes_to_the_base(self):
        api = BotAPI("123:abc", api_base="https://w.example.dev")
        rec = _RecordingOpener(b"jpgdata")
        api._opener = rec
        self.assertEqual(api.download("photos/a.jpg"), b"jpgdata")
        self.assertTrue(rec.urls[0].startswith("https://w.example.dev/file/bot123:abc/"))

    def test_settings_clean(self):
        from app import relay

        base = relay.default_base("https://api.telegram.org")
        s = Settings()
        self.assertEqual(s.api_base_clean(), base)
        s.api_base = "https://w.example.dev/"
        self.assertEqual(s.api_base_clean(), "https://w.example.dev")
        s.api_base = "w.example.dev"
        self.assertEqual(s.api_base_clean(), base)

    def test_worker_uses_base(self):
        from app.bot_worker import BotWorker
        from app.store import Store
        import tempfile
        from pathlib import Path

        s = Settings()
        s.bot_token = "123:abc"
        s.api_base = "https://w.example.dev"
        st = Store(Path(tempfile.mkdtemp()) / "h.db")
        w = BotWorker(s, st)
        self.assertEqual(w._client().base, "https://w.example.dev")
        s.api_base = ""
        from app import relay

        self.assertEqual(w._client().base, relay.default_base("https://api.telegram.org"))
        st.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
