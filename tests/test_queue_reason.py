# -*- coding: utf-8 -*-
"""اختبارات «ليش المنشور واقف»: كل منشور منتظر لازم يشرح سبب انتظاره."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import Settings  # noqa: E402
from app.queue_reason import (BACKLOG, BLANK, NO_PHOTO, OFF, REVIEW,  # noqa: E402
                              destination_warning, summarize, why_waiting)


def row(**kw):
    base = {"status": "held", "auto": 1, "needs_review": 0, "file_id": "big",
            "wait_reason": "", "due_at": None, "text_final": "منشور جاهز"}
    base.update(kw)
    return base


class WhyWaitingTest(unittest.TestCase):
    def setUp(self):
        self.s = Settings()
        self.s.auto_publish = True

    def test_auto_off_says_so(self):
        self.s.auto_publish = False
        self.assertEqual(why_waiting(row(), self.s), OFF)

    def test_blank_template_says_so(self):
        r = row(needs_review=1, text_final="منشور\n\nتلگرام :\nواتساب :")
        self.assertEqual(why_waiting(r, self.s), BLANK)

    def test_review_without_blank(self):
        r = row(needs_review=1, text_final="منشور فيه تلغرام بلا نقطتين")
        self.assertEqual(why_waiting(r, self.s), REVIEW)

    def test_no_photo_says_so_only_when_setting_off(self):
        self.assertEqual(why_waiting(row(file_id=""), self.s), "")   # الافتراضي: تنشر
        self.s.text_only_auto = False
        self.assertEqual(why_waiting(row(file_id=""), self.s), NO_PHOTO)

    def test_backlog_says_so(self):
        self.assertEqual(why_waiting(row(auto=0), self.s), BACKLOG)

    def test_source_cap_reason_is_shown(self):
        r = row(wait_reason="وصل حد المصدر (٢ باليوم) — ينشر بكرة")
        self.assertEqual(why_waiting(r, self.s), r["wait_reason"])

    def test_ready_post_has_no_reason(self):
        self.assertEqual(why_waiting(row(), self.s), "")

    def test_sent_and_ignored_are_quiet(self):
        self.assertEqual(why_waiting(row(status="sent"), self.s), "")
        self.assertEqual(why_waiting(row(status="ignored"), self.s), "")

    def test_empty_row(self):
        self.assertEqual(why_waiting({}, self.s), "")


class SummarizeTest(unittest.TestCase):
    def setUp(self):
        self.s = Settings()
        self.s.auto_publish = True

    def test_auto_off_gives_one_tap_action(self):
        self.s.auto_publish = False
        rows = [row(), row(), row()]
        text, action = summarize(rows, self.s)
        self.assertIn("3 منشورات منتظرة", text)
        self.assertIn(OFF, text)
        self.assertEqual(action, "auto_on")

    def test_interval_reason_has_no_action(self):
        text, action = summarize([row(due_at=1)], self.s)
        self.assertEqual(action, "")
        self.assertTrue(text)

    def test_nothing_waiting(self):
        self.assertEqual(summarize([], self.s), ("", ""))
        self.assertEqual(summarize([row(status="sent")], self.s), ("", ""))


class DestinationWarningTest(unittest.TestCase):
    def test_warns_when_auto_on_and_destination_is_me(self):
        s = Settings()
        s.auto_publish = True
        s.send_to_me = True
        text, action = destination_warning(s)
        self.assertIn("أرسل إليّ", text)
        self.assertEqual(action, "to_channel")

    def test_quiet_when_destination_is_the_channel(self):
        s = Settings()
        s.auto_publish = True
        s.send_to_me = False
        self.assertEqual(destination_warning(s), ("", ""))

    def test_quiet_when_auto_off(self):
        s = Settings()
        s.auto_publish = False
        s.send_to_me = True
        self.assertEqual(destination_warning(s), ("", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
