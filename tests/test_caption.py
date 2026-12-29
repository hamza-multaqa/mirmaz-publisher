# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.caption import (DEFAULT_BLOCK, build_caption, compose, norm_handle,  # noqa: E402
                         rebase_entities)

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
        """بلا عنوان: البلوك ينضاف بنهاية المنشور، والوسوم تبقى مثل ما هي."""
        src = "منشور بدون لابلز\n\n#وسم_اول\n#وسم_ثاني"
        out = build_caption(src, H, P)
        self.assertTrue(out.startswith(src))
        self.assertTrue(out.endswith(
            "\n\nللحجز والاستفسار:\n📱 معرّف تليكرام المكتبة: @mlq_tb\n"
            "📱 رقم واتساب المكتبة: 07721355700"))

    def test_missing_labels_no_hashtags(self):
        src = "منشور بسيط"
        out = build_caption(src, H, P)
        self.assertTrue(out.startswith("منشور بسيط\n\nللحجز والاستفسار:\n"))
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



ABWAB = (
    "السادس مينرادله أمنيات ينرادله أبواب 🎁\n"
    "\n"
    "يعلن الوكيل الحصري لمنصة أبواب 💛عن العرض الختامي للسنة على دورات السادس الإعدادي، "
    "ولمدة 7 أيام فقط⚡️\n"
    "\n"
    "150 ألف بدل 350 ألف ♦️للمادة الواحدة\n"
    "\n"
    "الفرصة بعدها موجودة والوقت الباقي تگدر تلحگ بي المنهج وتوصل للوزاري وانت مسيطر 🔥"
)


class TestCompose(unittest.TestCase):
    """منشورات أبواب: ماكو فراغات — ينضاف بلوك بنهاية النص، والنص الأصلي ما ينلمس."""

    def test_mirmaz_uses_fill(self):
        out, how = compose(SRC, H, P)
        self.assertEqual(how, "fill")
        self.assertEqual(out, EXPECTED)

    def test_abwab_appends_block_and_keeps_text(self):
        out, how = compose(ABWAB, H, P)
        self.assertEqual(how, "append")
        self.assertTrue(out.startswith(ABWAB))          # ولا حرف انغيّر
        self.assertTrue(out.endswith(
            "للحجز والاستفسار:\n📱 معرّف تليكرام المكتبة: @mlq_tb\n"
            "📱 رقم واتساب المكتبة: 07721355700"))
        self.assertIn("\n\nللحجز", out)

    def test_abwab_without_trailing_newline(self):
        src = "نص بلا نهاية سطر"
        out, _ = compose(src, H, P)
        self.assertTrue(out.startswith(src + "\n\nللحجز والاستفسار:"))

    def test_abwab_keeps_existing_blank_end(self):
        src = "نص\n\n"
        out, _ = compose(src, H, P)
        self.assertTrue(out.startswith(src + "للحجز والاستفسار:"))

    def test_append_can_be_turned_off(self):
        out, how = compose(ABWAB, H, P, "", False)
        self.assertEqual(how, "untouched")
        self.assertEqual(out, ABWAB)

    def test_custom_block_per_source(self):
        out, how = compose("منشور ثاني", H, P, "تواصل وياي:\n{handle} — {phone}")
        self.assertEqual(how, "append")
        self.assertTrue(out.endswith("تواصل وياي:\n@mlq_tb — 07721355700"))

    def test_default_block_has_both_placeholders(self):
        self.assertIn("{handle}", DEFAULT_BLOCK)
        self.assertIn("{phone}", DEFAULT_BLOCK)



class TestLabelsAnywhere(unittest.TestCase):
    """اللابلين ينلگون بأي مكان، وما يبلعون نص وراهم."""

    def test_labels_in_middle_of_caption(self):
        src = ("📱 معرّف تليكرام المكتبة:\n📱 رقم واتساب المكتبة:\n\n"
               "عرض خاص: خصم 20% على الملازم\nينتهي 31/12")
        out = build_caption(src, H, P)
        self.assertTrue(out.startswith(
            "📱 معرّف تليكرام المكتبة: @mlq_tb\n📱 رقم واتساب المكتبة: 07721355700"))
        self.assertTrue(out.endswith("عرض خاص: خصم 20% على الملازم\nينتهي 31/12"))

    def test_old_value_with_trailing_text_keeps_the_text(self):
        src = "📱 معرّف تليكرام المكتبة: @old_shop — للاستفسار راسلنا على الرقم"
        out = build_caption(src, H, P)
        self.assertIn("@mlq_tb — للاستفسار راسلنا على الرقم", out)
        self.assertNotIn("@old_shop", out)

    def test_sentence_after_label_is_not_swallowed(self):
        src = "📱 معرّف تليكرام المكتبة: تابعونا للمزيد"
        out = build_caption(src, H, P)
        self.assertIn("📱 معرّف تليكرام المكتبة: @mlq_tb تابعونا للمزيد", out)

    def test_both_labels_on_one_line(self):
        src = "📱 معرّف تليكرام المكتبة: 📱 رقم واتساب المكتبة:"
        out = build_caption(src, H, P)
        self.assertIn("@mlq_tb", out)
        self.assertIn("07721355700", out)
        self.assertEqual(out.count("رقم واتساب المكتبة"), 1)

    def test_phone_with_spaces_replaced_whole(self):
        src = "رقم واتساب المكتبة: 0770 000 0000"
        out = build_caption(src, H, P)
        self.assertIn("رقم واتساب المكتبة: 07721355700", out)
        self.assertNotIn("0770 000", out)

    def test_label_without_value_gets_value(self):
        src = "معرّف تليكرام المكتبة:"
        out = build_caption(src, H, P)
        self.assertTrue(out.startswith("معرّف تليكرام المكتبة: @mlq_tb"))


class GeneralTemplateTest(unittest.TestCase):
    """بلوك التعريف لازم ينعبّى بأي صياغة يكتبها أي مصدر — مو صياغة أبواب بس."""

    H = "@mlq_tb"
    P = "07721355700"

    def compose(self, text):
        from app.caption import compose_ex
        return compose_ex(text, self.H, self.P, "", True)

    def test_short_arabic_labels_filled_in_place(self):
        text = ("منهج العربي 💙\n\n"
                "🔴 احجز مقعدك الآن عبر مكتبة :\n"
                "تلگرام :\n"
                "واتساب :\n\n"
                "🏆 ابدأ رحلتك")
        out, how, block = self.compose(text)
        self.assertEqual(how, "fill")
        self.assertEqual(block, "")
        self.assertIn("تلگرام : @mlq_tb", out)
        self.assertIn("واتساب : 07721355700", out)
        self.assertNotIn("للحجز والاستفسار", out)      # ما انضاف بلوك ثاني
        self.assertTrue(out.endswith("🏆 ابدأ رحلتك"))

    def test_english_labels_filled(self):
        out, how, _b = self.compose("New course.\n\nContact us\nTelegram:\nWhatsApp:\n\nThanks")
        self.assertEqual(how, "fill")
        self.assertIn("Telegram: @mlq_tb", out)
        self.assertIn("WhatsApp: 07721355700", out)
        self.assertNotIn("للحجز", out)

    def test_bare_handle_and_number_replaced_where_they_sit(self):
        out, how, _b = self.compose("كورس جديد 🔥\n\nتواصل ويانا على @old_handle أو 0770 123 4567\n\nشكراً")
        self.assertEqual(how, "fill")
        self.assertIn("@mlq_tb", out)
        self.assertIn(self.P, out)
        self.assertNotIn("@old_handle", out)
        self.assertNotIn("0770 123 4567", out)
        self.assertNotIn("للحجز", out)

    def test_international_number_format_replaced(self):
        out, how, _b = self.compose("كورس\n\nواتساب : +964 770 123 4567")
        self.assertEqual(how, "fill")
        self.assertIn("واتساب : " + self.P, out)
        self.assertNotIn("+964", out)

    def test_own_block_without_labels_is_left_alone(self):
        text = "كورس جديد 🔥\n\nاحجز مقعدك الآن عبر مكتبة :\n\nشكراً"
        out, how, _b = self.compose(text)
        self.assertEqual(how, "untouched")
        self.assertEqual(out, text)                    # ما نضيف بلوك مكرّر

    def test_nothing_found_appends_once(self):
        out, how, block = self.compose("منشور عادي بلا معلومات تواصل")
        self.assertEqual(how, "append")
        self.assertTrue(block)
        self.assertEqual(out.count("للحجز والاستفسار"), 1)
        self.assertEqual(out.count("@mlq_tb"), 1)
        self.assertEqual(out.count(self.P), 1)

    def test_empty_lines_detected(self):
        from app.caption import empty_template_lines
        self.assertEqual(len(empty_template_lines("تلگرام :\nواتساب :")), 2)
        self.assertEqual(empty_template_lines("تلگرام : @x\nواتساب : 0770"), [])

    def test_filled_output_has_no_empty_lines(self):
        from app.caption import empty_template_lines
        out, _how, _b = self.compose("تلگرام :\nواتساب :")
        self.assertEqual(empty_template_lines(out), [])

    def test_duplicate_trailing_block_is_stripped(self):
        from app.caption import DEFAULT_BLOCK, render_block, strip_trailing_block
        block = render_block(DEFAULT_BLOCK, self.H, self.P)
        text = "تلگرام : @mlq_tb\nواتساب : 07721355700\n\n" + block
        self.assertEqual(strip_trailing_block(text, block),
                         "تلگرام : @mlq_tb\nواتساب : 07721355700")


if __name__ == "__main__":
    unittest.main(verbosity=2)

