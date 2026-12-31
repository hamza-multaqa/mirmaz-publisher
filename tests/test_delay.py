# -*- coding: utf-8 -*-
"""اختبارات تأخير النشر: الجدولة، الإلغاء، التعديل، والرجوع بعد إغلاق التطبيق."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())

from app.config import Settings, Source  # noqa: E402
from app.store import HELD, IGNORED, SENT, Store  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_bot import Base  # noqa: E402


class DelayTest(Base):
    def _end_window(self, key):
        """نحاكي انقضاء مدة التأخير: الوقت المجدول والأرضية الثابتة الاتنين يرجعوا لورا."""
        past = int(time.time()) - 1
        self.store.set_due(key, past)
        self.store.set_hold(key, past)

    def _queued(self, delay=5, text=None):
        self.settings.auto_publish = True
        self.settings.publish_delay = delay
        msg = self.message(mid=31, text=text) if text else self.message(mid=31)
        self.push(msg, uid=31)
        return self.store.items()[0]

    def test_zero_delay_publishes_immediately(self):
        self.settings.auto_publish = True
        self.settings.publish_delay = 0
        self.push(self.message(mid=30), uid=30)
        row = self.store.items()[0]
        self.assertEqual(row["status"], SENT)
        self.assertEqual(len(self.api.sent), 1)
        self.assertIsNone(row["due_at"])

    def test_delay_schedules_instead_of_publishing(self):
        row = self._queued(delay=5)
        self.assertEqual(row["status"], HELD)
        self.assertEqual(self.api.sent, [])
        self.assertGreaterEqual(int(row["due_at"]), int(time.time()) + 290)
        self.assertLessEqual(int(row["due_at"]), int(time.time()) + 310)
        self.assertEqual(int(self.items[-1].get("due_at") or 0), int(row["due_at"]))

    def test_not_due_yet_does_not_publish(self):
        self._queued(delay=5)
        self.w._publish_due()
        self.assertEqual(self.api.sent, [])
        self.assertEqual(self.store.items()[0]["status"], HELD)

    def test_publishes_when_window_ends(self):
        row = self._queued(delay=5)
        self._end_window(row["key"])
        self.w._publish_due()
        self.assertEqual(len(self.api.sent), 1)
        self.assertEqual(self.store.get(row["key"])["status"], SENT)
        self.assertIsNone(self.store.get(row["key"])["due_at"])
        # مرة ثانية ما ينشر مرتين
        self.w._publish_due()
        self.assertEqual(len(self.api.sent), 1)

    def test_cancel_during_window_never_publishes(self):
        row = self._queued()
        self.store.set_status(row["key"], IGNORED)
        self._end_window(row["key"])
        self.w._publish_due()
        self.assertEqual(self.api.sent, [])
        self.assertEqual(self.store.get(row["key"])["status"], IGNORED)

    def test_edit_during_window_publishes_edited_text(self):
        row = self._queued()
        self.store.update_text(row["key"], "نص معدّل من عنده")
        self._end_window(row["key"])
        self.w._publish_due()
        self.assertEqual(len(self.api.sent), 1)
        self.assertEqual(self.api.sent[0]["text"], "نص معدّل من عنده")

    def test_survives_restart(self):
        row = self._queued()
        key = row["key"]
        self._end_window(key)
        self.store.close()
        # تطبيق جديد على نفس الملف
        store2 = Store(Path(self.tmp) / "h.db")
        try:
            w2 = self.w
            w2.store = store2
            w2._publish_due()
            self.assertEqual(len(self.api.sent), 1)
            self.assertEqual(store2.get(key)["status"], SENT)
        finally:
            store2.close()

    def test_auto_off_holds_scheduled_post(self):
        row = self._queued()
        self.settings.auto_publish = False
        self._end_window(row["key"])
        self.w._publish_due()
        self.assertEqual(self.api.sent, [])
        self.assertEqual(self.store.get(row["key"])["status"], HELD)

    def test_unrecognised_post_never_scheduled(self):
        self.settings.auto_publish = True
        self.settings.publish_delay = 5
        self.settings.sources[0].append_block = False
        self.push(self.message(mid=32, text="كلام بلا أي بلوك تعريف\nتلغرام"), uid=32)
        row = self.store.items()[0]
        self.assertEqual(row["status"], HELD)
        self.assertIsNone(row["due_at"])
        self.assertTrue(row["needs_review"])

    def test_catchup_post_not_scheduled(self):
        self.settings.auto_publish = True
        self.settings.publish_delay = 5
        self.push(self.message(mid=33), uid=33, catchup=True)
        row = self.store.items()[0]
        self.assertIsNone(row["due_at"])
        self.assertEqual(row["status"], HELD)


class DelaySettingTest(unittest.TestCase):
    def test_default_zero_and_clamp(self):
        s = Settings()
        self.assertEqual(s.delay_minutes(), 0)
        s.publish_delay = 10
        self.assertEqual(s.delay_minutes(), 10)
        s.publish_delay = "15"
        self.assertEqual(s.delay_minutes(), 15)
        s.publish_delay = -4
        self.assertEqual(s.delay_minutes(), 0)
        s.publish_delay = 99999
        self.assertEqual(s.delay_minutes(), 1440)
        s.publish_delay = "خربان"
        self.assertEqual(s.delay_minutes(), 0)

    def test_old_settings_file_gets_zero(self):
        tmp = Path(tempfile.mkdtemp())
        p = tmp / "settings.json"
        p.write_text('{"bot_token": "1:a", "target_channel": "@m_almultaqa",'
                     ' "sources": [{"key": "@Mirmaz_Commercial"}]}', encoding="utf-8")
        s = Settings.load(p)
        self.assertEqual(s.publish_delay, 0)
        self.assertEqual(s.delay_minutes(), 0)


if __name__ == "__main__":
    unittest.main()
