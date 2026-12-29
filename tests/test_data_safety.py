# -*- coding: utf-8 -*-
"""اختبارات حماية البيانات: التحديث والترحيل ما يضيّعون حسابات ولا إعدادات.

هذا الاختبار جا من شكوى حقيقية بعد تحديث 1.4.0: «حساب أبواب اختفى من الإعدادات».
السبب المحتمل: حذف مصدر بالغلط ما كان بيه تأكيد ولا رجعة، والمصدر اللي ينضاف من
جديد يرجع فاضي (بلا بلوكه ولا معرّفه). هذي الاختبارات تثبّت: نسخة احتياطية،
رجوع من ملف خربان، حفظ الحقول المجهولة، ورجوع المصدر المحذوف ببلوكه.
"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import config  # noqa: E402
from app.config import SCHEMA_VERSION, Settings, Source  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.path = self.tmp / "settings.json"

    def write(self, data, path=None) -> None:
        (path or self.path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def read(self, path=None):
        return json.loads((path or self.path).read_text(encoding="utf-8"))


class BackupTest(Base):
    def test_save_keeps_previous_copy(self):
        s = Settings.load(self.path)
        s.bot_token = "111:first"
        s.save(self.path)
        s.bot_token = "222:second"
        s.save(self.path)
        self.assertEqual(Settings.load(self.path).bot_token, "222:second")
        bak = Path(str(self.path) + ".bak")
        self.assertTrue(bak.is_file())
        self.assertEqual(self.read(bak)["bot_token"], "111:first")

    def test_broken_file_falls_back_to_backup(self):
        s = Settings.load(self.path)
        s.bot_token = "333:kept"
        s.handle = "@mlq_tb"
        s.save(self.path)          # ماكو .bak بعد (الملف ما كان موجود)
        s.save(self.path)          # هسه .bak صار بيه نفس المحتوى
        self.path.write_text("{ هذي مو JSON", encoding="utf-8")
        again = Settings.load(self.path)
        self.assertEqual(again.bot_token, "333:kept")
        self.assertEqual(again.handle, "@mlq_tb")

    def test_broken_file_without_backup_gives_defaults(self):
        self.path.write_text("<<<", encoding="utf-8")
        self.assertEqual(Settings.load(self.path).bot_token, "")


class MigrationTest(Base):
    def test_schema_version_is_written(self):
        s = Settings.load(self.path)
        s.save(self.path)
        self.assertEqual(self.read()["schema_version"], SCHEMA_VERSION)

    def test_unknown_keys_survive_round_trip(self):
        data = {"bot_token": "444:t", "شي_من_نسخة_جاية": {"x": 1}}
        self.write(data)
        s = Settings.load(self.path)
        s.save(self.path)
        out = self.read()
        self.assertEqual(out["bot_token"], "444:t")
        self.assertEqual(out["شي_من_نسخة_جاية"], {"x": 1})

    def test_source_without_key_is_not_lost(self):
        data = {
            "bot_token": "555:t",
            "sources": [
                {"key": "@Mirmaz_Commercial"},
                {"label": "بلا مفتاح", "block": "بلوك مهم"},
            ],
        }
        self.write(data)
        s = Settings.load(self.path)
        self.assertEqual([x.key for x in s.sources], ["@Mirmaz_Commercial"])
        self.assertEqual(s.extra["_orphan_sources"][0]["block"], "بلوك مهم")
        s.save(self.path)
        self.assertEqual(self.read()["extra"]["_orphan_sources"][0]["block"], "بلوك مهم")


class SourceRestoreTest(Base):
    def setUp(self):
        super().setUp()
        self.s = Settings.load(self.path)
        self.s.sources = [
            Source(key="@Mirmaz_Commercial"),
            Source(key="@Abwaab_Iraq", label="أبواب", block="بلوك أبواب {handle}",
                   handle="@abwaab", whatsapp="0770", limit_count=3, limit_period="day"),
        ]

    def test_remove_remembers_everything(self):
        src = self.s.sources[1]
        self.assertTrue(self.s.remove_source(src))
        self.assertEqual(len(self.s.sources), 1)
        rec = self.s.remembered("@abwaab_iraq")
        self.assertIsNotNone(rec)
        self.assertEqual(rec["block"], "بلوك أبواب {handle}")
        self.assertEqual(rec["limit_count"], 3)
        self.assertEqual(rec["whatsapp"], "0770")

    def test_readd_restores_block_and_limits(self):
        self.s.remove_source(self.s.sources[1])
        back = self.s.add_source("@Abwaab_Iraq")
        self.assertIsNotNone(back)
        self.assertEqual(back.block, "بلوك أبواب {handle}")
        self.assertEqual(back.handle, "@abwaab")
        self.assertEqual(back.whatsapp, "0770")
        self.assertEqual(back.limit(), 3)
        self.assertEqual(back.period(), "day")
        self.assertEqual(back.label, "أبواب")
        # ما عادت مكرّرة بالذاكرة
        self.assertIsNone(self.s.remembered("@Abwaab_Iraq"))

    def test_readd_without_history_is_blank(self):
        src = self.s.add_source("@New_Source")
        self.assertEqual(src.block, "")
        self.assertEqual(src.handle, "")
        self.assertEqual(src.limit(), 0)

    def test_last_source_cannot_be_removed(self):
        self.s.sources = [Source(key="@only")]
        self.assertFalse(self.s.remove_source(self.s.sources[0]))
        self.assertEqual(len(self.s.sources), 1)

    def test_duplicate_add_is_refused(self):
        self.assertIsNone(self.s.add_source("@mirmaz_commercial"))
        self.assertEqual(len(self.s.sources), 2)

    def test_removed_source_survives_save_and_load(self):
        self.s.remove_source(self.s.sources[1])
        self.s.save(self.path)
        again = Settings.load(self.path)
        self.assertEqual([x.key for x in again.sources], ["@Mirmaz_Commercial"])
        self.assertIsNotNone(again.remembered("@Abwaab_Iraq"))
        back = again.add_source("@Abwaab_Iraq")
        self.assertEqual(back.block, "بلوك أبواب {handle}")


class SnapshotTest(Base):
    def setUp(self):
        super().setUp()
        self.old_appdata = os.environ.get("APPDATA")
        os.environ["APPDATA"] = str(self.tmp)
        self.data = self.tmp / config.app_data_dir().name

    def tearDown(self):
        if self.old_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.old_appdata

    def test_snapshot_copies_settings_and_history_once(self):
        (self.data / "settings.json").write_text('{"bot_token": "9:t"}', encoding="utf-8")
        (self.data / "history.db").write_bytes(b"SQLite format 3\x00")
        folder = config.snapshot_data("1.4.0")
        self.assertIsNotNone(folder)
        self.assertTrue((folder / "settings.json").is_file())
        self.assertTrue((folder / "history.db").is_file())
        self.assertEqual((folder / "settings.json").read_text(encoding="utf-8"),
                         '{"bot_token": "9:t"}')
        # مرة وحدة لكل نسخة — النسخة القديمة ما تنكتب عليها
        (self.data / "settings.json").write_text('{"bot_token": "10:t"}', encoding="utf-8")
        again = config.snapshot_data("1.4.0")
        self.assertEqual(again, folder)
        self.assertEqual((folder / "settings.json").read_text(encoding="utf-8"),
                         '{"bot_token": "9:t"}')

    def test_snapshot_keeps_only_last_three(self):
        (self.data / "settings.json").write_text("{}", encoding="utf-8")
        root = self.data / "backups"
        root.mkdir(parents=True, exist_ok=True)
        now = time.time()
        for i, name in enumerate(("1.0.0", "1.1.0", "1.2.0")):
            folder = root / name
            folder.mkdir()
            os.utime(folder, (now - 100 + i, now - 100 + i))
        config.snapshot_data("1.4.0")          # ينضاف، فيصيروا أربعة
        left = sorted(p.name for p in root.iterdir() if p.is_dir())
        self.assertEqual(left, ["1.1.0", "1.2.0", "1.4.0"])

    def test_no_files_means_no_folder(self):
        self.assertIsNone(config.snapshot_data("1.4.0"))
        self.assertFalse((self.data / "backups" / "1.4.0").is_dir())


class RebuildPendingTest(unittest.TestCase):
    """المنشورات المنتظرة لازم تنعاد صياغتها بعد أي إصلاح بالتعبئة."""

    ORIGINAL = (
        "منهج العربي كامل باشتراك واحد 💙\n\n"
        "🔴 احجز مقعدك الآن عبر مكتبة :\n"
        "تلگرام :\n"
        "واتساب :\n\n"
        "🏆 ابدأ رحلتك"
    )
    # نص انبنى بالنسخة الخربانة: القيم فاضية وبلوك زايد بنهايته
    BROKEN = ORIGINAL + (
        "\n\nللحجز والاستفسار:\n"
        "📱 معرّف تليكرام المكتبة: \n"
        "📱 رقم واتساب المكتبة: "
    )

    def setUp(self):
        from app.bot_worker import BotWorker
        from app.store import Store
        self.tmp = Path(tempfile.mkdtemp())
        self.store = Store(self.tmp / "history.db")
        self.settings = Settings()
        self.settings.sources = [Source(key="@Abwaab_Iraq", label="أبواب")]
        self.worker = BotWorker(self.settings, self.store)
        self.key = "123:5"
        self.store.add(self.key, 123, 5, self.ORIGINAL, self.BROKEN,
                       status="held", source_key="@Abwaab_Iraq", source_label="أبواب")

    def tearDown(self):
        self.store.close()

    def test_pending_post_is_rebuilt_in_place(self):
        fixed = self.worker.rebuild_pending()
        self.assertEqual(fixed, 1)
        final = self.store.get(self.key)["text_final"]
        self.assertIn("تلگرام : @mlq_tb", final)
        self.assertIn("واتساب : 07721355700", final)
        self.assertEqual(final.count("للحجز والاستفسار"), 0)   # ما انضاف بلوك ثاني
        self.assertEqual(final.count("@mlq_tb"), 1)

    def test_rebuild_is_idempotent(self):
        self.worker.rebuild_pending()
        first = self.store.get(self.key)["text_final"]
        self.assertEqual(self.worker.rebuild_pending(), 0)
        self.assertEqual(self.store.get(self.key)["text_final"], first)

    def test_manual_edit_is_never_touched(self):
        self.store.update_text(self.key, "نص عدّله هو بيده")
        self.assertEqual(self.worker.rebuild_pending(), 0)
        self.assertEqual(self.store.get(self.key)["text_final"], "نص عدّله هو بيده")

    def test_sent_posts_are_not_rebuilt(self):
        self.store.finish(self.key, "sent", posted_msg_id=9)
        self.assertEqual(self.worker.rebuild_pending(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
