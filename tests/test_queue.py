# -*- coding: utf-8 -*-
"""اختبارات طابور النشر: الفاصل بين المنشورات + حد كل مصدر + الثبات بعد الإغلاق."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())

from app.config import Settings, Source  # noqa: E402
from app.store import HELD, SENT, Store  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_bot import ABWAB_TEXT, Base  # noqa: E402


class IntervalTest(Base):
    """الفاصل بين منشور ومنشور (الافتراضي ساعتين)."""

    def setUp(self):
        super().setUp()
        self.settings.auto_publish = True

    def test_first_post_goes_now(self):
        self.push(self.message(mid=1), uid=1)
        row = self.store.items()[0]
        self.assertEqual(row["status"], SENT)
        self.assertEqual(len(self.api.sent), 1)

    def test_second_post_waits_the_interval(self):
        self.push(self.message(mid=1), uid=1)
        self.push(self.message(mid=2), uid=2)
        rows = {r["msg_id"]: r for r in self.store.items()}
        second = rows[2]
        self.assertEqual(second["status"], HELD)
        self.assertEqual(len(self.api.sent), 1)
        gap = int(second["due_at"]) - int(time.time())
        self.assertGreaterEqual(gap, 7190)
        self.assertLessEqual(gap, 7210)

    def test_zero_interval_publishes_everything(self):
        self.settings.publish_interval = 0
        self.push(self.message(mid=1), uid=1)
        self.push(self.message(mid=2), uid=2)
        self.assertEqual(len(self.api.sent), 2)
        self.assertEqual(self.store.count_pending(), 0)

    def test_interval_counts_manual_publish_too(self):
        key = self.store.add("555:9", 555, 9, "نص", "نص", source_key="@Mirmaz_Commercial",
                             source_label="Mirmaz")
        self.assertTrue(key)
        self.w._publish("555:9", manual=True)
        self.push(self.message(mid=1), uid=1)
        row = [r for r in self.store.items() if r["msg_id"] == 1][0]
        self.assertEqual(row["status"], HELD)
        self.assertGreaterEqual(int(row["due_at"]) - int(time.time()), 7190)

    def test_interval_holds_after_restart(self):
        self.push(self.message(mid=1), uid=1)
        self.push(self.message(mid=2), uid=2)
        second = [r for r in self.store.items() if r["msg_id"] == 2][0]
        due = int(second["due_at"])
        # تطبيق جديد على نفس الملف: يعيد الترتيب بنفس الوقت
        store2 = Store(Path(self.tmp) / "h.db")
        try:
            w2 = self.w
            w2.store = store2
            w2._plan_queue()
            again = int(store2.get(second["key"])["due_at"])
            self.assertLessEqual(abs(again - due), 2)
        finally:
            store2.close()

    def test_oldest_goes_first(self):
        self.settings.publish_interval = 30
        self.push(self.message(mid=1), uid=1)      # ينشر فوراً
        self.push(self.message(mid=2), uid=2)
        self.push(self.message(mid=3), uid=3)
        rows = {r["msg_id"]: r for r in self.store.items()}
        self.assertLess(int(rows[2]["due_at"]), int(rows[3]["due_at"]))

    def test_interval_does_not_touch_unrecognised_post(self):
        self.settings.publish_interval = 0
        self.settings.sources[0].append_block = False
        self.push(self.message(mid=5, text="كلام بلا بلوك\nواتساب"), uid=5)
        row = self.store.items()[0]
        self.assertEqual(row["status"], HELD)
        self.assertIsNone(row["due_at"])
        self.assertEqual(self.api.sent, [])

    def test_delay_and_interval_take_the_later(self):
        self.settings.publish_delay = 10
        self.push(self.message(mid=1), uid=1)
        first = self.store.items()[0]
        self.assertEqual(first["status"], HELD)
        self.assertGreaterEqual(int(first["due_at"]) - int(time.time()), 590)


class LimitTest(Base):
    """حد النشر لكل مصدر: المنشور الزايد ينتظر ولا ينرمى."""

    def setUp(self):
        super().setUp()
        self.settings.auto_publish = True
        self.settings.publish_interval = 0          # نعزل الحد عن الفاصل
        self.settings.sources = [
            Source(key="@Mirmaz_Commercial", limit_count=2),
            Source(key="@Abwaab_Iraq", label="أبواب", limit_count=3),
        ]

    def _abwab(self, mid, uid):
        return self.push(self.message(mid=mid, chat_id=777, username="Abwaab_Iraq",
                                      text=ABWAB_TEXT), uid=uid)

    def test_source_over_limit_waits_with_reason(self):
        for i in range(1, 4):
            self.push(self.message(mid=i), uid=i)
        rows = sorted(self.store.items(), key=lambda r: r["msg_id"])
        self.assertEqual([r["status"] for r in rows], [SENT, SENT, HELD])
        self.assertEqual(len(self.api.sent), 2)
        self.assertIn("حد المصدر", rows[2]["wait_reason"])
        self.assertIsNone(rows[2]["due_at"])

    def test_limit_is_per_source(self):
        for i in range(1, 3):
            self.push(self.message(mid=i), uid=i)       # مرمزان: خلص حده
        self._abwab(10, 10)
        self._abwab(11, 11)
        self._abwab(12, 12)
        self._abwab(13, 13)                              # الرابع فوق حد أبواب
        rows = {r["msg_id"]: r for r in self.store.items()}
        self.assertEqual(rows[13]["status"], HELD)
        self.assertIn("حد المصدر", rows[13]["wait_reason"])
        self.assertEqual(len(self.api.sent), 5)          # ٢ مرمزان + ٣ أبواب

    def test_month_period_counts_the_whole_month(self):
        self.settings.sources[0].limit_period = "month"
        self.settings.sources[0].limit_count = 1
        self.push(self.message(mid=1), uid=1)
        self.push(self.message(mid=2), uid=2)
        rows = sorted(self.store.items(), key=lambda r: r["msg_id"])
        self.assertEqual(rows[1]["status"], HELD)
        self.assertIn("شهر", rows[1]["wait_reason"])

    def test_limit_zero_means_no_limit(self):
        self.settings.sources[0].limit_count = 0
        for i in range(1, 6):
            self.push(self.message(mid=i), uid=i)
        self.assertEqual(len(self.api.sent), 5)
        self.assertEqual(self.store.count_pending(), 0)

    def test_waiting_post_is_not_dropped_and_shows_in_queue(self):
        for i in range(1, 4):
            self.push(self.message(mid=i), uid=i)
        queued = self.store.pending()
        self.assertEqual(len(queued), 1)
        self.assertEqual(queued[0]["msg_id"], 3)

    def test_yesterday_posts_do_not_count_today(self):
        key = self.store.add("555:90", 555, 90, "نص", "نص", source_key="@Mirmaz_Commercial")
        self.assertTrue(key)
        self.store.finish("555:90", SENT, posted_msg_id=1)
        self.store._exec("UPDATE items SET posted_at = '2026-01-01 09:00:00' WHERE key = ?",
                         ("555:90",))
        for i in range(1, 3):
            self.push(self.message(mid=i), uid=i)
        self.assertEqual(len(self.api.sent), 2)


class QueueSettingTest(unittest.TestCase):
    def test_default_interval_is_two_hours(self):
        s = Settings()
        self.assertEqual(s.publish_interval, 120)
        self.assertEqual(s.interval_minutes(), 120)

    def test_interval_clamped(self):
        s = Settings()
        s.publish_interval = -5
        self.assertEqual(s.interval_minutes(), 0)
        s.publish_interval = 99999
        self.assertEqual(s.interval_minutes(), 1440)
        s.publish_interval = "45"
        self.assertEqual(s.interval_minutes(), 45)

    def test_old_settings_file_gets_two_hours(self):
        tmp = Path(tempfile.mkdtemp())
        p = tmp / "settings.json"
        p.write_text('{"bot_token": "1:a", "sources": [{"key": "@Mirmaz_Commercial"}]}',
                     encoding="utf-8")
        s = Settings.load(p)
        self.assertEqual(s.interval_minutes(), 120)
        self.assertEqual(s.sources[0].limit(), 0)

    def test_source_limit_fields_survive_save_and_load(self):
        tmp = Path(tempfile.mkdtemp())
        p = tmp / "settings.json"
        s = Settings()
        s.sources = [Source(key="@Mirmaz_Commercial", limit_count=2, limit_period="month")]
        s.save(p)
        back = Settings.load(p)
        self.assertEqual(back.sources[0].limit(), 2)
        self.assertEqual(back.sources[0].period(), "month")
        self.assertEqual(back.sources[0].limit_label(), "2 بالشهر")


if __name__ == "__main__":
    unittest.main()
