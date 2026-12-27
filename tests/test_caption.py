# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.caption import build_caption, norm_handle, rebase_entities  # noqa: E402

# النص كما يوصل من @Mirmaz_Commercial (من صورة IMG_9270)
SRC = (
    "سجّل بالكورس الثاني لمادة الاحياء وحصّل الأول مجاني ويه الأستاذ مصطفى الحافظ.\n"
    "الكورس الثاني يبدأ من الفصل الخامس. 📚\n"
    "\n"
    "🔹 كورس ثاني مع امتحانات إلكترونية بـ100 ألف\n"
    "🔹 كورس ثاني مع امتحانات حضوريّة بـ150 ألف\n"
    "\n"
    "سجّل هسه وخلي التفوق أول أهدافك للسنة الجديدة\n"
    "\n"
    "للحجز والاستفسار:\n"
    "📱 معرّف تليگرام المكتبة:\n"
    "📱 رقم واتساب المكتبة:\n"
    "\n"
    "#اني_مرمزان_وانت\n"
    "#نادي_مرمزان_السري"
)

# النص كما نشره هو (من صورة IMG_9271) - الفرق بس القيمتين
EXPECTED = SRC.replace(
    "📱 معرّف تليگرام المكتبة:\n📱 رقم واتساب المكتبة:",
    "📱 معرّف تليگرام المكتبة: @mlq_tb\n📱 رقم واتساب المكتبة: 07721355700",
)

H, P = "@mlq_tb", "07721355700"


class TestCaption(unittest.TestCase):
    def test_real_post(self):
        self.assertEqual(build_caption(SRC, H, P), EXPECTED)

    def test_spelling_variants(self):
        for word in ["تليكرام", "تيليجرام", "تلغرام", "تلگرام", "تلجرام", "تليگرام", "تلیگرام"]:
            src = "سطر\n📱 معرّف %s المكتبة:\n📱 رقم واتساب المكتبة:\n#وسم" % word
            out = build_caption(src, H, P)
            self.assertIn("📱 معرّف %s المكتبة: @mlq_tb" % word, out, word)
            self.assertIn("📱 رقم واتساب المكتبة: 07721355700", out)
            self.assertTrue(out.endswith("#وسم"))

    def test_whatsapp_variants(self):
        for word in ["واتساب", "وتساب", "واتس اب", "واتسآب"]:
            src = "📱 معرّف تليكرام المكتبة:\n📱 رقم %s المكتبة:" % word
            out = build_caption(src, H, P)
            self.assertIn("@mlq_tb", out)
            self.assertIn("07721355700", out)

    def test_no_emoji_and_trailing_spaces(self):
        src = "معرّف تليكرام المكتبة:   \nرقم واتساب المكتبة:      \n#وسم"
        out = build_caption(src, H, P)
        self.assertEqual(out, "معرّف تليكرام المكتبة: @mlq_tb\nرقم واتساب المكتبة: 07721355700\n#وسم")

    def test_old_value_replaced(self):
        src = "معرّف تليكرام المكتبة: @old_shop\nرقم واتساب المكتبة: 07700000000"
        out = build_caption(src, H, P)
        self.assertEqual(out, "معرّف تليكرام المكتبة: @mlq_tb\nرقم واتساب المكتبة: 07721355700")

    def test_idempotent(self):
        once = build_caption(SRC, H, P)
        twice = build_caption(once, H, P)
        self.assertEqual(once, twice)

    def test_missing_labels_with_hashtags(self):
        src = "منشور بدون لابلز\n\n#وسم_اول\n#وسم_ثاني"
        out = build_caption(src, H, P)
        self.assertEqual(
            out,
            "منشور بدون لابلز\n\nللحجز والاستفسار:\n"
            "📱 معرّف تليكرام المكتبة: @mlq_tb\n"
            "📱 رقم واتساب المكتبة: 07721355700\n#وسم_اول\n#وسم_ثاني",
        )

    def test_missing_labels_no_hashtags(self):
        src = "منشور بسيط"
        out = build_caption(src, H, P)
        self.assertTrue(out.startswith("منشور بسيط\nللحجز والاستفسار:\n"))
        self.assertTrue(out.endswith("07721355700"))

    def test_heading_present_labels_missing(self):
        src = "منشور\n\nللحجز والاستفسار:\n#وسم"
        out = build_caption(src, H, P)
        self.assertEqual(
            out,
            "منشور\n\nللحجز والاستفسار:\n"
            "📱 معرّف تليكرام المكتبة: @mlq_tb\n"
            "📱 رقم واتساب المكتبة: 07721355700\n#وسم",
        )

    def test_only_one_label(self):
        src = "📱 معرّف تليكرام المكتبة:\n#وسم"
        out = build_caption(src, H, P)
        self.assertEqual(
            out,
            "📱 معرّف تليكرام المكتبة: @mlq_tb\n📱 رقم واتساب المكتبة: 07721355700\n#وسم",
        )
        src2 = "📱 رقم واتساب المكتبة:\n#وسم"
        out2 = build_caption(src2, H, P)
        self.assertEqual(
            out2,
            "📱 معرّف تليكرام المكتبة: @mlq_tb\n📱 رقم واتساب المكتبة: 07721355700\n#وسم",
        )

    def test_crlf(self):
        src = "سطر\r\n📱 معرّف تليكرام المكتبة:\r\n#وسم"
        out = build_caption(src, H, P)
        self.assertEqual(out, "سطر\r\n📱 معرّف تليكرام المكتبة: @mlq_tb\r\n📱 رقم واتساب المكتبة: 07721355700\r\n#وسم")

    def test_handle_without_at(self):
        self.assertEqual(norm_handle("mlq_tb"), "@mlq_tb")
        self.assertEqual(norm_handle(" @mlq_tb "), "@mlq_tb")
        self.assertEqual(norm_handle(""), "")

    def test_empty_text(self):
        out = build_caption("", H, P)
        self.assertIn("@mlq_tb", out)
        self.assertIn("07721355700", out)

    def test_entities_rebased(self):
        src = "عنوان عريض\nمعرّف تليكرام المكتبة:\nرقم واتساب المكتبة:"
        ents = [
            {"type": "bold", "offset": 0, "length": 10},
            {"type": "text_link", "offset": 13, "length": 9, "url": "https://t.me/x"},
        ]
        out = build_caption(src, H, P)
        new = rebase_entities(ents, src, out, H, P)
        self.assertEqual(len(new), 2)
        first = new[0]
        self.assertEqual(out[first["offset"]:first["offset"] + first["length"]], "عنوان عريض")
        self.assertEqual(new[1]["url"], "https://t.me/x")
        second = new[1]
        self.assertEqual(out[second["offset"]:second["offset"] + second["length"]], src[13:22])


class TestEntities(unittest.TestCase):
    """تنسيقات تليكرام: إزاحات Bot API بـUTF-16، فلازم تبقى صح ورة التعديل."""

    def test_offsets_shift_after_fill(self):
        src = "📱 معرّف تليگرام المكتبة:\n📱 رقم واتساب المكتبة:"
        # bold على «واتساب المكتبة» بالإزاحة UTF-16
        start = src.index("واتساب المكتبة")
        u16_start = len(src[:start].encode("utf-16-le")) // 2
        ents = [{"type": "bold", "offset": u16_start,
                 "length": len("واتساب المكتبة".encode("utf-16-le")) // 2}]
        out = build_caption(src, H, P)
        new = rebase_entities(ents, src, out, H, P)
        self.assertEqual(len(new), 1)
        got = out.encode("utf-16-le")[2 * new[0]["offset"]:2 * (new[0]["offset"] + new[0]["length"])]
        self.assertEqual(got.decode("utf-16-le"), "واتساب المكتبة")

    def test_emoji_before_entity_keeps_alignment(self):
        src = "📚 📚 سطر\nمعرّف تليكرام المكتبة:\nرقم واتساب المكتبة:"
        start = src.index("سطر")
        u16 = len(src[:start].encode("utf-16-le")) // 2
        ents = [{"type": "bold", "offset": u16, "length": 3}]
        out = build_caption(src, H, P)
        new = rebase_entities(ents, src, out, H, P)[0]
        got = out.encode("utf-16-le")[2 * new["offset"]:2 * (new["offset"] + new["length"])]
        self.assertEqual(got.decode("utf-16-le"), "سطر")

    def test_empty_entities(self):
        self.assertEqual(rebase_entities([], "a", "b", H, P), [])
        self.assertEqual(rebase_entities(None, "a", "b", H, P), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
