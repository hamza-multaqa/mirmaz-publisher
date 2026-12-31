# -*- coding: utf-8 -*-
"""اختبارات قارئ بوت الأعمال: الفلترة، منع التكرار، الجلب، النشر."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())

from app.bot_worker import BotWorker  # noqa: E402
from app.proxy import ProxyConfig  # noqa: E402
from app.config import Settings, Source  # noqa: E402
from app.store import FAILED, HELD, IGNORED, SENT, Store  # noqa: E402

SRC_TEXT = (
    "كورس ثاني لمادة الاحياء ويه الأستاذ مصطفى الحافظ.\n\n"
    "للحجز والاستفسار:\n"
    "📱 معرّف تليگرام المكتبة:\n"
    "📱 رقم واتساب المكتبة:\n\n"
    "#اني_مرمزان_وانت"
)


class FakeAPI:
    token = "123:abc"
    proxy = ProxyConfig()

    def via(self):
        return "مباشر"

    def __init__(self):
        self.sent = []
        self.updates = []
        self.photos = []

    def get_me(self):
        return {"id": 42, "username": "multaqa_bot"}

    def get_updates(self, offset=0, timeout=0, allowed=None, limit=100):
        out, self.updates = self.updates, []
        return out

    def get_chat(self, chat_id):
        return {"id": -1001, "title": "مكتبة الملتقى / الموصل",
                "username": "m_almultaqa", "type": "channel"}

    def get_chat_member(self, chat_id, user_id):
        return {"status": "administrator", "can_post_messages": True}

    def get_business_connection(self, cid):
        return {"id": cid, "is_enabled": True, "user_chat_id": 777}

    def get_file(self, file_id):
        return "photos/file_%s.jpg" % file_id

    def download(self, path, max_bytes=None):
        return b"\xff\xd8fakejpegdata"

    def send_photo(self, chat_id, photo, caption="", entities=None,
                   business_connection_id=None):
        self.sent.append({"kind": "photo", "chat": chat_id, "text": caption,
                          "entities": entities})
        return {"message_id": 900}

    def send_message(self, chat_id, text, entities=None,
                     business_connection_id=None, disable_preview=False):
        self.sent.append({"kind": "text", "chat": chat_id, "text": text,
                          "entities": entities})
        return {"message_id": 901}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ["APPDATA"] = self.tmp
        self.settings = Settings()
        self.settings.bot_token = "123:abc"
        self.settings.target_channel = "@m_almultaqa"
        self.settings.send_to_me = False
        self.settings.user_chat_id = 777
        self.settings.business_connection_id = "conn1"
        self.settings.connection_enabled = True
        self.settings.sources = [Source(key="@Mirmaz_Commercial")]
        self.store = Store(Path(self.tmp) / "h.db")
        self.w = BotWorker(self.settings, self.store)
        self.api = FakeAPI()
        self.w._api = self.api
        self.items = []
        self.w.sig_item.connect(lambda d: self.items.append(d))

    def tearDown(self):
        self.store.close()

    # -- مساعدات ---------------------------------------------------------
    def message(self, mid=1, chat_id=555, username="Mirmaz_Commercial",
                text=SRC_TEXT, photo=True, date=1766400000):
        m = {
            "message_id": mid,
            "chat": {"id": chat_id, "type": "private",
                     "username": username, "first_name": "مرمزان"},
            "date": int(date),
            "caption": text,
            "caption_entities": [{"type": "bold", "offset": 0, "length": 9}],
        }
        if photo:
            m["photo"] = [
                {"file_id": "small", "file_size": 120, "width": 90, "height": 90},
                {"file_id": "big", "file_size": 9000, "width": 800, "height": 800},
            ]
        return m

    def push(self, msg, uid=10, catchup=False):
        return self.w._handle({"update_id": uid, "business_message": msg}, catchup=catchup)


class ReadingTest(Base):
    def test_accepts_message_from_source(self):
        self.assertTrue(self.push(self.message()))
        rows = self.store.items()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["status"], HELD)
        self.assertIn("@mlq_tb", row["text_final"])
        self.assertIn("07721355700", row["text_final"])
        self.assertTrue(row["media_path"])
        self.assertTrue(Path(row["media_path"]).exists())
        self.assertEqual(len(self.items), 1)

    def test_ignores_other_chats(self):
        self.assertFalse(self.push(self.message(username="someone_else", chat_id=999)))
        self.assertEqual(self.store.items(), [])

    def test_ignores_empty_message(self):
        self.assertFalse(self.push(self.message(text="", photo=False)))
        self.assertEqual(self.store.items(), [])

    def test_dedupe_same_update(self):
        self.assertTrue(self.push(self.message(mid=7), uid=70))
        self.assertFalse(self.push(self.message(mid=7), uid=70))
        self.assertFalse(self.push(self.message(mid=7), uid=71))   # نفس الرسالة بupdate ثاني
        self.assertEqual(len(self.store.items()), 1)

    def test_last_update_id_saved(self):
        self.push(self.message(mid=3), uid=33)
        self.assertEqual(self.store.kv_get("last_update_id"), "33")

    def test_connection_update_saved(self):
        self.settings.business_connection_id = ""
        self.settings.connection_enabled = False
        states = []
        self.w.sig_conn.connect(lambda s, t: states.append(s))
        self.w._handle({"update_id": 5, "business_connection": {
            "id": "conn9", "is_enabled": True, "user_chat_id": 4242,
            "user": {"id": 1, "first_name": "حمزة"}}})
        self.assertEqual(self.settings.business_connection_id, "conn9")
        self.assertEqual(self.settings.user_chat_id, 4242)
        self.assertTrue(self.settings.connection_enabled)
        self.assertEqual(states, ["ok"])


class CatchUpTest(Base):
    def test_old_catchup_never_auto_publishes(self):
        """منشور قديم (أسبوع مثلاً) ما ينشر لحاله أول ما يفتح البرنامج."""
        self.settings.auto_publish = True
        self.push(self.message(), uid=11, catchup=True)     # تاريخه قديم
        row = self.store.items()[0]
        self.assertEqual(row["status"], HELD)
        self.assertEqual(int(row["auto"] or 0), 0)
        self.assertEqual(self.api.sent, [])

    def test_fresh_catchup_auto_publishes(self):
        """منشور وصل والتطبيق مسكّر قبل ساعة: ينشر لحاله (آخر ٢٤ ساعة)."""
        self.settings.auto_publish = True
        self.push(self.message(date=int(time.time()) - 3600), uid=14, catchup=True)
        row = self.store.items()[0]
        self.assertEqual(row["status"], SENT)
        self.assertEqual(len(self.api.sent), 1)

    def test_live_message_auto_publishes_when_enabled(self):
        self.settings.auto_publish = True
        self.push(self.message(), uid=12, catchup=False)
        row = self.store.items()[0]
        self.assertEqual(row["status"], SENT)
        self.assertEqual(len(self.api.sent), 1)
        self.assertEqual(self.api.sent[0]["chat"], "@m_almultaqa")
        self.assertEqual(row["posted_msg_id"], 900)

    def test_live_message_waits_when_auto_off(self):
        self.push(self.message(), uid=13)
        self.assertEqual(self.store.items()[0]["status"], HELD)
        self.assertEqual(self.api.sent, [])


class BacklogProofTest(Base):
    """الدليل: منشور يوصل والتطبيق مسكّر، وبعدها يفتح التطبيق → ينشر بلا أي ضغطة."""

    def test_post_that_arrived_while_app_was_closed_publishes_on_open(self):
        self.settings.auto_publish = True
        arrived = int(time.time()) - 2 * 3600          # وصل قبل ساعتين والتطبيق مسكّر
        self.api.updates = [{
            "update_id": 41,
            "business_message": self.message(mid=41, date=arrived),
        }]
        # «فتح التطبيق»: نفس مسار الإقلاع (جلب اللي وصل وانت مسكّر ← الطابور ← نشر)
        self.assertTrue(self.w._startup())
        rows = self.store.items()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], SENT)
        self.assertEqual(len(self.api.sent), 1)
        self.assertIn("@mlq_tb", self.api.sent[0]["text"])

    def test_stale_backlog_is_rearmed_only_inside_window(self):
        self.settings.auto_publish = False
        self.push(self.message(mid=51, date=int(time.time()) - 3600), uid=51, catchup=True)
        self.push(self.message(mid=52, date=int(time.time()) - 30 * 3600), uid=52, catchup=True)
        self.assertEqual(self.store.items()[0]["status"], HELD)
        self.assertEqual(self.w.rearm_backlog(), 1)      # الطازج بس
        autos = {r["msg_id"]: int(r["auto"] or 0) for r in self.store.items()}
        self.assertEqual(autos[51], 1)
        self.assertEqual(autos[52], 0)

    def test_untouched_post_publishes_without_review(self):
        """منشور عنده بلوكه وما بيه شي ينعبّى: ينشر مثل ما هو (ما يوقف للنظر)."""
        self.settings.auto_publish = True
        text = "كورس جديد 🔥\n\nاحجز مقعدك الآن عبر مكتبة :\n\nشكراً"
        self.push(self.message(mid=61, text=text, date=int(time.time())), uid=61)
        row = self.store.items()[0]
        self.assertEqual(int(row["needs_review"] or 0), 0)
        self.assertEqual(row["status"], SENT)

    def test_blank_template_blocks_manual_publish(self):
        """سطر بلوك فاضي = ما ينشر، ويتوقف بجملة تشرح السبب."""
        key = "999:1"
        self.store.add(key, 999, 1, "نص", "منشور\n\nتلگرام :\nواتساب :", status=HELD)
        self.w._publish(key, manual=True)
        row = self.store.get(key)
        self.assertEqual(row["status"], HELD)
        self.assertIn("بلوك التعريف فاضي", row["error"] or "")
        self.assertEqual(self.api.sent, [])


class IntervalOffTest(Base):
    """عطل «من ضفنا التوقيتات المنشورات توقفت».

    المنشور كان ينحجز على وقت محسوب بالفاصل (١٢٠ دقيقة)، ولو المستخدم طفّى
    الفاصل يبقى معلّق على وقته القديم — لأن due_at كان ينحسب بـmax مع القيمة
    المحفوظة، يعني ما يرجع لورا أبداً. هسه ينحسب من جديد كل جولة.
    """

    def test_interval_off_releases_post_stuck_with_old_due(self):
        self.settings.auto_publish = True
        self.settings.publish_interval = 120
        self.push(self.message(mid=81), uid=81)          # الأول ينشر فوراً
        self.push(self.message(mid=82), uid=82)          # الثاني ينحجز +١٢٠ دقيقة
        stuck = [r for r in self.store.items() if r["status"] == HELD][0]
        self.assertGreater(int(stuck["due_at"]) - int(time.time()), 60 * 60)
        # المستخدم طفّى التوقيتات
        self.settings.publish_interval = 0
        self.w._publish_due()
        self.assertEqual(self.store.get(stuck["key"])["status"], SENT)

    def test_interval_off_then_restart_publishes_catchup_post(self):
        """حالته بالحرف: التوقيتات مطفية، منشور وصل والتطبيق مسكّر، بعدها يفتح → ينشر."""
        self.settings.auto_publish = True
        self.settings.publish_interval = 0
        self.settings.publish_delay = 0
        self.api.updates = [{
            "update_id": 91,
            "business_message": self.message(mid=91, date=int(time.time()) - 3600),
        }]
        self.assertTrue(self.w._startup())
        rows = self.store.items()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], SENT)
        self.assertEqual(len(self.api.sent), 1)


class SchedulerDestinationTest(Base):
    """النشر التلقائي لازم ينشر بنفس وجهة النشر اليدوي — مو لمكان ثاني.

    الاثنين يمشون على نفس _publish و_destination، فالفحص هنا على **معرّف القناة**
    نفسه، مو بس إن «انبعت شي».
    """

    def test_scheduler_publishes_to_the_channel_id(self):
        self.settings.auto_publish = True
        self.settings.send_to_me = False
        self.settings.publish_interval = 0
        self.push(self.message(mid=101), uid=101)
        row = self.store.items()[0]
        self.assertEqual(row["status"], SENT)
        self.assertEqual(len(self.api.sent), 1)
        self.assertEqual(self.api.sent[0]["chat"], "@m_almultaqa")
        self.assertNotEqual(self.api.sent[0]["chat"], self.settings.user_chat_id)

    def test_scheduler_uses_channel_after_restart_too(self):
        self.settings.auto_publish = True
        self.settings.send_to_me = False
        self.settings.publish_interval = 0
        self.api.updates = [{
            "update_id": 102,
            "business_message": self.message(mid=102, date=int(time.time()) - 600),
        }]
        self.assertTrue(self.w._startup())
        self.assertEqual(len(self.api.sent), 1)
        self.assertEqual(self.api.sent[0]["chat"], "@m_almultaqa")

    def test_both_paths_share_one_destination_rule(self):
        """إذا الوجهة «أرسل إليّ» الاثنين يوصلون له؛ وإذا القناة الاثنين للقناة."""
        self.settings.auto_publish = True
        self.settings.publish_interval = 0
        self.settings.send_to_me = True
        self.push(self.message(mid=103), uid=103)          # تلقائي
        self.assertEqual(self.api.sent[-1]["chat"], self.settings.user_chat_id)
        self.settings.send_to_me = False
        self.push(self.message(mid=104), uid=104)          # تلقائي للقناة
        self.assertEqual(self.api.sent[-1]["chat"], "@m_almultaqa")
        key = self.store.items()[-1]["key"]
        self.w._publish(key, manual=True)                  # يدوي لنفس الوجهة
        self.assertEqual(self.api.sent[-1]["chat"], "@m_almultaqa")


class TextOnlyTest(Base):
    """منشور بلا صورة: كان ما ينشر تلقائياً أبداً — صار ينشر مثل غيره (إعداد)."""

    def test_text_only_post_auto_publishes_to_the_channel(self):
        self.settings.auto_publish = True
        self.settings.publish_interval = 0
        self.settings.send_to_me = False
        self.push(self.message(mid=111, text=SRC_TEXT, photo=False), uid=111)
        row = self.store.items()[0]
        self.assertEqual(row["status"], SENT)
        self.assertEqual(self.api.sent[0]["chat"], "@m_almultaqa")
        self.assertEqual(self.api.sent[0]["kind"], "text")

    def test_setting_off_keeps_text_only_waiting(self):
        self.settings.auto_publish = True
        self.settings.text_only_auto = False
        self.push(self.message(mid=112, text=SRC_TEXT, photo=False), uid=112)
        row = self.store.items()[0]
        self.assertEqual(row["status"], HELD)
        self.assertEqual(int(row["auto"] or 0), 0)
        self.assertEqual(self.api.sent, [])

    def test_rearm_brings_text_only_back_when_allowed(self):
        self.settings.auto_publish = False
        self.push(self.message(mid=113, text=SRC_TEXT, photo=False,
                               date=int(time.time()) - 600), uid=113, catchup=True)
        self.assertEqual(int(self.store.items()[0]["auto"] or 0), 0)
        self.assertEqual(self.w.rearm_backlog(), 1)

    def test_composed_tag_does_not_block_publishing(self):
        """شيب «بلوك التعريف مضاف من عندنا» تنبيه بس — مو مانع."""
        self.settings.auto_publish = True
        self.settings.publish_interval = 0
        self.settings.send_to_me = False
        self.settings.sources = [Source(key="@Abwaab_Iraq")]
        text = "منشور أبواب بلا أي بلوك تعريف"
        self.push(self.message(mid=114, chat_id=777, username="Abwaab_Iraq",
                               text=text, photo=False), uid=114)
        row = self.store.items()[0]
        self.assertEqual(int(row["composed"] or 0), 1)      # البلوك انضاف من عندنا
        self.assertEqual(int(row["needs_review"] or 0), 0)  # بس ما يوقف النشر
        self.assertEqual(row["status"], SENT)


class PublishTest(Base):
    def _queued(self):
        self.push(self.message(mid=21), uid=21)
        return self.store.items()[0]["key"]

    def test_publish_to_channel_with_photo(self):
        key = self._queued()
        self.w._publish(key)
        self.assertEqual(len(self.api.sent), 1)
        sent = self.api.sent[0]
        self.assertEqual(sent["kind"], "photo")
        self.assertIn("@mlq_tb", sent["text"])
        self.assertEqual(self.store.get(key)["status"], SENT)

    def test_publish_to_me(self):
        key = self._queued()
        self.settings.send_to_me = True
        self.w._publish(key)
        self.assertEqual(self.api.sent[0]["chat"], 777)
        self.assertEqual(self.store.get(key)["status"], SENT)

    def test_publish_without_connection_fails_cleanly(self):
        key = self._queued()
        self.settings.send_to_me = True
        self.settings.user_chat_id = 0
        posts = []
        self.w.sig_post.connect(lambda r: posts.append(r))
        self.w._publish(key)
        self.assertEqual(posts[0]["status"], FAILED)
        self.assertIn("مربوط", posts[0]["error"])
        self.assertEqual(self.store.get(key)["status"], FAILED)

    def test_publish_keeps_his_edited_text(self):
        key = self._queued()
        self.store.update_text(key, "نص عدّله هو بنفسه")
        self.w._publish(key)
        self.assertEqual(self.api.sent[0]["text"], "نص عدّله هو بنفسه")

    def test_long_caption_splits_into_two_messages(self):
        long_text = "سطر طويل " * 200          # أطول من 1024 حرف
        self.assertTrue(self.push(self.message(mid=22, text=long_text), uid=22))
        key = self.store.items()[0]["key"]
        self.w._publish(key)
        kinds = [s["kind"] for s in self.api.sent]
        self.assertEqual(kinds, ["photo", "text"])
        self.assertEqual(self.store.get(key)["status"], SENT)


ABWAB_TEXT = (
    "السادس مينرادله أمنيات ينرادله أبواب 🎁\n\n"
    "يعلن الوكيل الحصري لمنصة أبواب 💛عن العرض الختامي للسنة على دورات السادس الإعدادي.\n\n"
    "الفرصة بعدها موجودة والوقت الباقي تگدر تلحگ بي المنهج وتوصل للوزاري وانت مسيطر 🔥"
)


class AbwabTest(Base):
    def setUp(self):
        super().setUp()
        self.settings.sources = [
            Source(key="@Mirmaz_Commercial"),
            Source(key="@Abwaab_Iraq", label="أبواب"),
        ]

    def test_abwab_post_gets_block_and_is_marked(self):
        msg = self.message(mid=51, chat_id=777, username="Abwaab_Iraq", text=ABWAB_TEXT)
        self.assertTrue(self.push(msg, uid=51))
        row = self.store.items()[0]
        self.assertTrue(row["text_final"].startswith(ABWAB_TEXT))
        self.assertIn("للحجز والاستفسار:", row["text_final"])
        self.assertIn("@mlq_tb", row["text_final"])
        self.assertEqual(int(row["composed"] or 0), 1)
        self.assertTrue(self.items[-1]["composed"])

    def test_abwab_with_block_off_leaves_text_alone(self):
        self.settings.sources[1].append_block = False
        msg = self.message(mid=52, chat_id=777, username="Abwaab_Iraq", text=ABWAB_TEXT)
        self.push(msg, uid=52)
        row = self.store.items()[0]
        self.assertEqual(row["text_final"], ABWAB_TEXT)
        self.assertEqual(int(row["composed"] or 0), 0)

    def test_mirmaz_post_not_marked_composed(self):
        self.push(self.message(mid=53), uid=53)
        self.assertEqual(int(self.store.items()[0]["composed"] or 0), 0)


class UnrecognisedTest(Base):
    """منشور ما انعرف نصه: ما ينشر تلقائياً أبداً، ويتعلّم إنه يحتاج تدقيق."""

    def test_unrecognised_post_never_auto_publishes(self):
        self.settings.auto_publish = True
        self.settings.sources[0].append_block = False
        self.push(self.message(mid=71, text="كلام عادي\nتواصل على تلغرام"), uid=71)
        row = self.store.items()[0]
        self.assertEqual(row["status"], HELD)
        self.assertEqual(int(row["needs_review"] or 0), 1)
        self.assertEqual(self.api.sent, [])

    def test_unrecognised_post_flagged_in_signal(self):
        self.settings.sources[0].append_block = False
        self.push(self.message(mid=72, text="كلام عادي\nتلغرام"), uid=72)
        self.assertTrue(self.items[-1]["needs_review"])

    def test_recognised_post_is_not_flagged(self):
        self.push(self.message(mid=73), uid=73)            # مرمزان: تعبئة
        self.assertEqual(int(self.store.items()[0]["needs_review"] or 0), 0)

    def test_appended_post_is_not_flagged(self):
        self.settings.sources = [Source(key="@Abwaab_Iraq")]
        self.push(self.message(mid=74, chat_id=777, username="Abwaab_Iraq",
                               text=ABWAB_TEXT), uid=74)
        row = self.store.items()[0]
        self.assertEqual(int(row["needs_review"] or 0), 0)
        self.assertEqual(int(row["composed"] or 0), 1)


class SeenChatsTest(Base):
    """كل حساب يجي منّه منشور ينكتب، حتى لو مو مسجّل كمصدر (كشف أبواب)."""

    def test_unknown_sender_recorded_and_signalled(self):
        unknown = []
        self.w.sig_unknown.connect(lambda d: unknown.append(d))
        self.push(self.message(mid=61, chat_id=999, username="abwaab_sender",
                               text=ABWAB_TEXT), uid=61)
        self.assertEqual(self.store.items(), [])        # ما ينزل بالطابور
        chats = self.store.seen_chats()
        self.assertEqual(len(chats), 1)
        self.assertEqual(chats[0]["username"], "abwaab_sender")
        self.assertEqual(chats[0]["chat_id"], 999)
        self.assertEqual(unknown[0]["username"], "abwaab_sender")
        self.assertEqual(unknown[0]["chat_id"], 999)

    def test_known_sender_recorded_with_count(self):
        self.push(self.message(mid=62), uid=62)
        self.push(self.message(mid=63), uid=63)
        chats = self.store.seen_chats()
        self.assertEqual(chats[0]["username"], "Mirmaz_Commercial")
        self.assertEqual(int(chats[0]["msg_count"]), 2)


class EditDeleteTest(Base):
    def test_source_edit_updates_queued_text(self):
        self.push(self.message(mid=31), uid=31)
        key = self.store.items()[0]["key"]
        self.w._handle({"update_id": 32, "edited_business_message": {
            "message_id": 31, "chat": {"id": 555, "username": "Mirmaz_Commercial"},
            "caption": "نص جديد من مرمزان\n\n📱 معرّف تليگرام المكتبة:\n📱 رقم واتساب المكتبة:"}})
        row = self.store.get(key)
        self.assertIn("نص جديد من مرمزان", row["text_original"])
        self.assertIn("@mlq_tb", row["text_final"])

    def test_his_own_edit_is_not_overwritten(self):
        self.push(self.message(mid=32), uid=32)
        key = self.store.items()[0]["key"]
        self.store.update_text(key, "عدّله هو")
        self.w._handle({"update_id": 33, "edited_business_message": {
            "message_id": 32, "chat": {"id": 555, "username": "Mirmaz_Commercial"},
            "caption": "نص جديد"}})
        self.assertEqual(self.store.get(key)["text_final"], "عدّله هو")

    def test_deleted_message_is_ignored(self):
        self.push(self.message(mid=33), uid=33)
        key = self.store.items()[0]["key"]
        self.w._handle({"update_id": 34, "deleted_business_messages": {
            "chat": {"id": 555, "username": "Mirmaz_Commercial"},
            "message_ids": [33]}})
        row = self.store.get(key)
        self.assertEqual(row["status"], IGNORED)
        self.assertIn("انمسح", row["error"])


class CheckTest(Base):
    def test_check_reports_ready(self):
        out = {}
        self.w.sig_check.connect(lambda d: out.update(d))
        self.w._check()
        self.assertTrue(out["token"]["ok"])
        self.assertTrue(out["connection"]["ok"])
        self.assertTrue(out["channel"]["ok"])

    def test_check_flags_missing_token(self):
        self.settings.bot_token = ""
        self.w._api = None
        out = {}
        self.w.sig_check.connect(lambda d: out.update(d))
        self.w._check()
        self.assertFalse(out["token"]["ok"])
        self.assertEqual(out["token"]["state"], "missing")


if __name__ == "__main__":
    unittest.main()
