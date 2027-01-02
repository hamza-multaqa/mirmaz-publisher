# -*- coding: utf-8 -*-
"""اختبارات الإعدادات: تحميل ملف قديم، والحقول الجديدة، والحفظ.

هذا الاختبار جا من عطل حقيقي: نسخة 1.3.3 كانت تنهب عند الفتح لأي واحد عنده
settings.json محفوظ، لأن load() كانت تقرا حقول الداتاكلاس غلط.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import (DEFAULT_CHANNEL, DEFAULT_HANDLE, SCHEMA_VERSION,  # noqa: E402
                        Settings, Source)

# ملف إعدادات بشكل نسخة 1.3.2 (بلا api_base، وبيه حقول قديمة من 1.2)
OLD_SETTINGS = {
    "bot_token": "123456:AAF-old-token",
    "business_connection_id": "conn_old",
    "user_chat_id": 7712345678,
    "connection_enabled": True,
    "bot_username": "@Mul_test_bot",
    "sources": [
        {"key": "@Mirmaz_Commercial", "label": "مرمزان التجاري", "enabled": True,
         "handle": "", "whatsapp": "", "block": "", "append_block": True},
        {"key": "@Abwaab_Iraq", "label": "أبواب", "enabled": True},
    ],
    "send_to_me": False,
    "target_channel": "@m_almultaqa",
    "target_title": "مكتبة الملتقى / الموصل",
    "handle": "@mlq_tb",
    "whatsapp": "07721355700",
    "proxy_mode": "manual",
    "proxy_url": "192.168.1.10:8080",
    "proxy_user": "",
    "proxy_pass": "",
    "auto_publish": False,
    "autostart": True,
    "setup_done": True,
    # حقول من نسخ أقدم — لازم تنشال بلا مشاكل
    "api_id": 20405123,
    "api_hash": "9f2c8a7d",
    "phone": "+9647712345678",
    "target_id": 123,
    "target_username": "mlq_tb",
}


class LoadOldFileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.path = self.tmp / "settings.json"

    def write(self, data) -> None:
        self.path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_old_file_turns_autostart_on(self):
        """«يشتغل مع الويندوز» صار تلقائي: أي ملف قديم بينفعّل، حتى لو كان مطفي."""
        data = dict(OLD_SETTINGS)
        data["schema_version"] = 4
        data["autostart"] = False
        self.write(data)
        s = Settings.load(self.path)
        self.assertTrue(s.autostart)
        self.assertEqual(s.schema_version, SCHEMA_VERSION)

    def test_new_settings_start_with_autostart_on(self):
        self.assertTrue(Settings().autostart)


    def test_dead_relay_address_is_cleared(self):
        """وسيط Netlify وقف: أي إعداد قديم يشير له ينشال ويرجع للوسيط المدمج."""
        data = dict(OLD_SETTINGS)
        data["schema_version"] = 5
        data["api_base"] = "https://multaqa-proxy.netlify.app/9e1f82830e24df879b49163f349db9e9e9c9dad8"
        self.write(data)
        s = Settings.load(self.path)
        self.assertEqual(s.api_base, "")
        from app import relay

        self.assertEqual(s.api_base_clean(), relay.default_base("https://api.telegram.org"))

    def test_custom_relay_address_is_kept(self):
        data = dict(OLD_SETTINGS)
        data["schema_version"] = 5
        data["api_base"] = "https://example.test/relay"
        self.write(data)
        s = Settings.load(self.path)
        self.assertEqual(s.api_base_clean(), "https://example.test/relay")

    def test_loads_132_file_without_crashing(self):
        self.write(OLD_SETTINGS)
        s = Settings.load(self.path)                 # كان ينهب هون
        self.assertEqual(s.bot_token, "123456:AAF-old-token")
        self.assertEqual(s.target_channel, "@m_almultaqa")
        self.assertFalse(s.send_to_me)
        self.assertEqual(len(s.sources), 2)
        self.assertEqual(s.sources[1].key, "@Abwaab_Iraq")
        self.assertTrue(s.sources[0].append_block)
        self.assertEqual(s.proxy_mode, "manual")
        self.assertEqual(s.proxy_url, "192.168.1.10:8080")

    def test_new_field_defaults_when_missing(self):
        self.write(OLD_SETTINGS)
        s = Settings.load(self.path)
        self.assertEqual(s.api_base, "")            # افتراضي = الوسيط المدمج
        from app import relay

        self.assertEqual(s.api_base_clean(), relay.default_base("https://api.telegram.org"))

    def test_new_field_round_trip(self):
        self.write(OLD_SETTINGS)
        s = Settings.load(self.path)
        s.api_base = "https://mirmaz-api.example.workers.dev/"
        s.save(self.path)
        again = Settings.load(self.path)
        self.assertEqual(again.api_base, "https://mirmaz-api.example.workers.dev/")
        self.assertEqual(again.api_base_clean(), "https://mirmaz-api.example.workers.dev")
        self.assertEqual(again.bot_token, s.bot_token)
        self.assertEqual(len(again.sources), 2)

    def test_missing_file_gives_defaults(self):
        s = Settings.load(self.tmp / "nope.json")
        self.assertEqual(s.bot_token, "")
        self.assertEqual(s.target_channel, DEFAULT_CHANNEL)
        self.assertEqual(s.handle, DEFAULT_HANDLE)
        self.assertTrue(s.send_to_me)

    def test_broken_file_gives_defaults(self):
        self.path.write_text("{ هذي مو JSON", encoding="utf-8")
        s = Settings.load(self.path)
        self.assertEqual(s.bot_token, "")

    def test_old_target_username_is_not_a_channel(self):
        data = dict(OLD_SETTINGS)
        data.pop("target_channel")
        data["target_username"] = "mlq_tb"          # حساب شخصي مو قناة
        self.write(data)
        s = Settings.load(self.path)
        self.assertEqual(s.target_channel, DEFAULT_CHANNEL)

    def test_unknown_keys_ignored(self):
        data = dict(OLD_SETTINGS)
        data["شي_غريب"] = {"x": 1}
        self.write(data)
        s = Settings.load(self.path)
        self.assertEqual(s.bot_token, OLD_SETTINGS["bot_token"])

    def test_source_defaults(self):
        src = Source(key="@x")
        self.assertTrue(src.append_block)
        self.assertEqual(src.block, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
