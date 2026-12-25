# -*- coding: utf-8 -*-
"""اختبار الجلب عند الفتح (catch-up): الأقدم أول، بلا تكرار، بحد 50، وبلا نشر تلقائي."""
import asyncio
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import Settings, Source
from app.store import Store
from app.telegram_worker import CATCHUP_LIMIT, TelegramWorker


class Msg:
    def __init__(self, i, text="نص", media=True, out=False):
        self.id = i
        self.chat_id = 111
        self.message = text
        self.media = media
        self.out = out
        self.date = datetime(2026, 12, 24, 20, i % 60, tzinfo=timezone.utc)
        self.entities = None


class FakeClient:
    def __init__(self, msgs):
        self._msgs = msgs
        self.sent = []

    async def get_messages(self, entity, limit=None):
        return list(self._msgs)[:limit]

    async def download_media(self, msg, file=None):
        return None


class CatchUpTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = Store(Path(self.tmp) / "h.db")
        self.settings = Settings()
        self.settings.sources = [Source(key="@Mirmaz_Commercial")]
        self.settings.auto_publish = True   # حتى نتأكد إن الجلب ما ينشر تلقائي
        self.w = TelegramWorker(self.settings, self.store)

    def run_catchup(self, msgs):
        self.w._client = FakeClient(msgs)
        self.w._sources_by_id = {111: self.settings.sources[0]}
        self.w._entities = {111: object()}
        asyncio.run(self.w._catch_up())

    def test_queues_oldest_first_and_skips_known(self):
        msgs = [Msg(5), Msg(4), Msg(3), Msg(2), Msg(1)]   # كما يرجعها تليكرام: الأحدث أول
        self.store.add("111:3", 111, 3, "قديم", "قديم", status="sent")
        self.run_catchup(msgs)
        rows = self.store._conn.execute(
            "SELECT msg_id FROM items WHERE status='held' ORDER BY rowid").fetchall()
        self.assertEqual([r[0] for r in rows], [1, 2, 4, 5])   # 3 مسجّلة من قبل، والباقي الأقدم أول

    def test_second_run_adds_nothing(self):
        msgs = [Msg(2), Msg(1)]
        self.run_catchup(msgs)
        self.run_catchup(msgs)
        self.assertEqual(len(self.store.items()), 2)

    def test_cap_is_50(self):
        msgs = [Msg(i) for i in range(80, 0, -1)]
        self.run_catchup(msgs)
        self.assertEqual(len(self.store.items()), CATCHUP_LIMIT)

    def test_no_auto_publish_during_catchup(self):
        self.run_catchup([Msg(1)])
        row = self.store.items()[0]
        self.assertEqual(row["status"], "held")           # مو "sent" ولا "sending"
        self.assertEqual(int(row["auto"] or 0), 0)

    def test_keeps_message_time(self):
        self.run_catchup([Msg(7)])
        row = self.store.items()[0]
        self.assertTrue(row["arrived_at"].startswith("2026-12-24"))  # وقت الرسالة مو وقت الفتح

    def test_skips_outgoing_and_empty(self):
        self.run_catchup([Msg(3, out=True), Msg(2, text="", media=False), Msg(1)])
        self.assertEqual([r["msg_id"] for r in self.store.items()], [1])


if __name__ == "__main__":
    unittest.main()
