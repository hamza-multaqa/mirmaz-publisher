# -*- coding: utf-8 -*-
"""سكربت تطوير: يرسم شاشات التطبيق كصور (بلا تليكرام)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("APPDATA", "/tmp/demo-appdata")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QObject, Qt, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.caption import build_caption, compose_ex  # noqa: E402
from app.config import Settings, Source  # noqa: E402
from app.store import Store  # noqa: E402
from app.ui.checklist import ChecklistDialog  # noqa: E402
from app.ui.main_window import MainWindow, PreviewDialog  # noqa: E402
from app.ui.theme import apply_theme  # noqa: E402
from app import autostart as _autostart  # noqa: E402


class _DemoRegistry:
    """محاكاة مفتاح ويندوز حتى تطلع صورة الإعدادات مثل ما تطلع عند حمزة."""

    supported = True
    value = _autostart.command_for(r"C:\Users\Hamza\Desktop\MultaqaPublisher.exe")

    def get(self):
        return self.value

    def set(self, value):
        self.value = value
        return True

    def delete(self):
        self.value = ""
        return True


_autostart.backend = lambda: _DemoRegistry()
# الصورة للعرض بس: على لينكس Path("C:\\...") مو ملف موجود، فنكتب نص الحالة الصحي
_DEMO_EXE = r"C:\Users\Hamza\Desktop\MultaqaPublisher.exe"
_autostart.status = lambda settings=None, be=None, current=None: {
    "supported": True,
    "registered": _autostart.command_for(_DEMO_EXE),
    "exe": _DEMO_EXE,
    "healthy": True,
    "text": ("يشتغل مع الويندوز ✓ — يفتح لحاله أول ما تشتغل الحاسبة، بالخلفية بلا نافذة.\n"
             "المسار المسجّل: \u200e" + _DEMO_EXE + "\u200e"),
}

OUT = Path("/workspace/shots")
OUT.mkdir(exist_ok=True)

SRC = (
    "سجّل بالكورس الثاني لمادة الاحياء وحصّل الأول مجاني ويه الأستاذ مصطفى الحافظ.\n"
    "الكورس الثاني يبدأ من الفصل الخامس. 📚\n\n"
    "🔹 كورس ثاني مع امتحانات إلكترونية بـ100 ألف\n"
    "🔹 كورس ثاني مع امتحانات حضوريّة بـ150 ألف\n\n"
    "سجّل هسه وخلي التفوق أول أهدافك للسنة الجديدة\n\n"
    "للحجز والاستفسار:\n"
    "📱 معرّف تليگرام المكتبة:\n"
    "📱 رقم واتساب المكتبة:\n\n"
    "#اني_مرمزان_وانت\n#نادي_مرمزان_السرّي"
)


class FakeWorker(QObject):
    sig_state = Signal(str, str)
    sig_error = Signal(str)
    sig_me = Signal(str)
    sig_channel = Signal(str)
    sig_conn = Signal(str, str)
    sig_item = Signal(dict)
    sig_post = Signal(dict)
    sig_check = Signal(dict)
    sig_source = Signal(str)
    sig_unknown = Signal(dict)
    sig_net = Signal(dict)

    def __init__(self):
        super().__init__()
        self.check_result = {
            "token": {"ok": True, "state": "ok",
                      "text": "التوكن شغّال ✓ — البوت @multaqa_pub_bot"},
            "connection": {"ok": False, "state": "missing",
                           "text": "البوت لسه مو مربوط بحسابك — راجع خطوة الربط بتليكرام."},
            "channel": {"ok": True, "state": "ok", "text": "البوت يقدر ينشر بالقناة ✓"},
        }

    def publish(self, *a, **k):
        pass

    def refresh(self, *a, **k):
        pass

    def check(self):
        self.sig_check.emit(self.check_result)

    def test_connection(self):
        self.sig_net.emit({
            "rows": [
                {"label": "بروكسي 192.168.1.10:8080", "ok": True, "text": "نجح ✓"},
                {"label": "مباشر", "ok": False,
                 "text": "فشل — تليكرام ما رد بالوقت المحدد — النت بطيء أو الاتصال محجوب."},
            ],
            "ok": True, "best": "بروكسي 192.168.1.10:8080", "pac": "", "mode": "auto",
        })

    def stop(self):
        pass


def post_image() -> str:
    """صورة منشور تجريبية (شعار المكتبة على خلفية فاتحة)."""
    from PIL import Image

    d = Path(os.environ["APPDATA"]) / "MultaqaPublisher" / "media"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "post.jpg"
    canvas = Image.new("RGB", (900, 1100), (247, 240, 231))
    logo = Image.open(ROOT / "assets" / "logo.png").convert("RGBA").resize((420, 420))
    canvas.paste(logo, (240, 250), logo)
    bar = Image.new("RGB", (900, 90), (133, 10, 54))
    canvas.paste(bar, (0, 950))
    canvas.save(p, quality=92)
    return str(p)


def grab(w, name: str, events: int = 8) -> None:
    app = QApplication.instance()
    w.show()
    for _ in range(events):
        app.processEvents()
    pix = w.grab()
    pix.save(str(OUT / name))
    print("saved", name, pix.width(), pix.height())
    w.hide()


def main() -> None:
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    apply_theme(app)

    settings = Settings()
    settings.bot_token = "123456789:AAE-demo-token-not-real"
    settings.bot_username = "@multaqa_pub_bot"
    settings.business_connection_id = "conn_demo"
    settings.connection_enabled = True
    settings.user_chat_id = 7712345678
    settings.target_channel = "@m_almultaqa"
    settings.target_title = "مكتبة الملتقى / الموصل"
    settings.setup_done = True
    settings.auto_publish = True
    settings.publish_delay = 10
    settings.publish_interval = 120
    settings.sources = [
        Source(key="@Mirmaz_Commercial", label="مرمزان التجاري", limit_count=2),
        Source(key="@Abwaab_Iraq", label="أبواب", limit_count=3),
    ]

    data_dir = Path(os.environ["APPDATA"]) / "MultaqaPublisher"
    data_dir.mkdir(parents=True, exist_ok=True)
    store = Store(data_dir / "shots.db")
    store.clear_all()
    img = post_image()
    final = build_caption(SRC, settings.handle, settings.whatsapp)
    store.add("9001:441", 9001, 441, SRC, final, status="held",
              source_key="@Mirmaz_Commercial", source_label="مرمزان التجاري",
              arrived_at="2026-12-27 13:42:11", update_id=441, file_id="demo1")
    store.set_media("9001:441", img)
    second = build_caption(
        "كورس ثاني لمادة الكيمياء ويه الأستاذ علي الحسيني.\n\nللحجز والاستفسار:\n"
        "📱 معرّف تليكرام المكتبة:\n📱 رقم واتساب المكتبة:\n\n#مرمزان",
        settings.handle, settings.whatsapp,
    )
    store.add("9001:430", 9001, 430, "x", second, status="held",
              source_label="مرمزان التجاري", arrived_at="2026-12-27 11:20:02",
              update_id=430)
    store.set_media("9001:430", img)
    abwab_src = (
        "السادس مينرادله أمنيات ينرادله أبواب 🎁\n\n"
        "يعلن الوكيل الحصري لمنصة أبواب 💛عن العرض الختامي للسنة على دورات السادس الإعدادي،"
        " ولمدة 7 أيام فقط⚡️\n\n"
        "150 ألف بدل 350 ألف ♦️للمادة الواحدة\n\n"
        "الفرصة بعدها موجودة والوقت الباقي تگدر تلحگ بي المنهج وتوصل للوزاري وانت مسيطر 🔥"
    )
    abwab_final, _how, abwab_block = compose_ex(
        abwab_src, settings.handle, settings.whatsapp, "", True
    )
    store.add("777:88", 777, 88, abwab_src, abwab_final, status="held",
              source_key="@Abwaab_Iraq", source_label="أبواب",
              arrived_at="2026-12-27 14:05:40", update_id=88,
              composed=True, block_used=abwab_block)
    review_text = (
        "منشور من مرمزان بلا سطور فراغات\n\nعرض على ملازم الصف السادس، التفاصيل بالصورة."
    )
    store.add("555:77", 555, 77, review_text, review_text, status="held",
              source_key="@Mirmaz_Commercial", source_label="مرمزان التجاري",
              arrived_at="2026-12-27 13:50:12", update_id=77, needs_review=True)
    old = build_caption(
        "ملزمة الرياضيات السادس العلمي — الطبعة الجديدة.\n\nللحجز والاستفسار:\n"
        "📱 معرّف تليكرام المكتبة:\n📱 رقم واتساب المكتبة:",
        settings.handle, settings.whatsapp,
    )
    store.add("9001:418", 9001, 418, "x", old, status="sent", source_label="مرمزان التجاري",
              arrived_at="2026-12-26 18:03:44", update_id=418)
    store.finish("9001:418", "sent", posted_msg_id=11223)
    store.add("9001:405", 9001, 405, "x", old, status="sent", source_label="مرمزان التجاري",
              arrived_at="2026-12-26 12:15:09", update_id=405)
    store.finish("9001:405", "sent", posted_msg_id=11200)
    store.add("9001:399", 9001, 399, "x", old, status="failed", source_label="مرمزان التجاري",
              arrived_at="2026-12-25 20:41:30", update_id=399)
    store.finish("9001:399", "failed", error="البوت ما عنده صلاحية ينشر بالقناة. خليه أدمن بيها.")
    store.add("9001:390", 9001, 390, "x", old, status="ignored", source_label="مرمزان التجاري",
              arrived_at="2026-12-25 09:10:00", update_id=390)

    import time as _t
    store.set_due("777:88", int(_t.time()) + 7 * 60)
    store.set_wait_reason("9001:430", "وصل حد المصدر (2 باليوم) — ينشر بكرة")

    store.remember_chat(555, "Mirmaz_Commercial", "مرمزان التجاري", "2026-12-27 13:42:11")
    store.remember_chat(555, "Mirmaz_Commercial", "مرمزان التجاري", "2026-12-27 11:20:02")
    store.remember_chat(777, "Abwaab_Iraq", "أبواب", "2026-12-27 14:05:40")
    store.remember_chat(888, "abwaab_mosul", "أبواب — الموصول", "2026-12-27 12:31:05")

    worker = FakeWorker()
    win = MainWindow(settings, store, worker)
    win.resize(1440, 900)
    worker.sig_me.emit("@multaqa_pub_bot")
    worker.sig_channel.emit("مكتبة الملتقى / الموصل (@m_almultaqa)")
    worker.sig_state.emit("online", "متصل — ناطر منشورات مرمزان.")
    win.refresh()
    grab(win, "1-dashboard.png")

    win._set_page(1)
    win.refresh_inbox()
    if win.lst.count():
        win.lst.setCurrentRow(0)
    grab(win, "2-incoming.png")

    win.lst.setCurrentRow(1)
    grab(win, "2b-incoming-review.png")

    # منشور واقف لأن مصدره وصل حده
    for i in range(win.lst.count()):
        if win.lst.item(i).data(Qt.UserRole) == "9001:430":
            win.lst.setCurrentRow(i)
            break
    grab(win, "2c-incoming-limit.png")
    # تحذير الوجهة: النشر التلقائي شغّال بس «أرسل إليّ»
    settings.send_to_me = True
    win._apply_dest()
    win.refresh()
    grab(win, "2e-incoming-dest-warning.png")
    settings.send_to_me = False
    win._apply_dest()
    win.refresh()

    # الطابور فاضي (حالة حمزة بالصورة): لازم يبيّن ليش فاضي، مو شاشة ميتة
    empty_store = Store(data_dir / "empty.db")
    empty_store.clear_all()
    empty = MainWindow(settings, empty_store, worker)
    empty.resize(1440, 900)
    empty._set_page(1)
    empty.refresh_inbox()
    grab(empty, "2d-incoming-empty.png")

    win._set_page(2)
    grab(win, "3-history.png")

    win._set_page(3)
    win.settings_page.on_net({
        "rows": [
            {"label": "بروكسي 192.168.1.10:8080", "ok": True, "text": "نجح ✓"},
            {"label": "مباشر", "ok": False,
             "text": "فشل — تليكرام ما رد بالوقت المحدد — النت بطيء أو الاتصال محجوب."},
        ],
        "ok": True, "best": "بروكسي 192.168.1.10:8080", "pac": "", "mode": "auto",
    })
    grab(win, "4-settings.png")
    # نفس الصفحة بس نازلة للأسفل (المصادر + محادثات شافها البوت)
    for area in win.settings_page.findChildren(type(win.history_area)):
        bar = area.verticalScrollBar()
        bar.setValue(bar.maximum())
    grab(win, "4b-settings-sources.png")
    # كارت حد النشر لكل مصدر
    for area in win.settings_page.findChildren(type(win.history_area)):
        bar = area.verticalScrollBar()
        bar.setValue(int(bar.maximum() * 0.62))
    grab(win, "4c-settings-limits.png")
    # كارت التوقيتات + «يشتغل مع الويندوز»
    for area in win.settings_page.findChildren(type(win.history_area)):
        bar = area.verticalScrollBar()
        bar.setValue(int(bar.maximum() * 0.86))
    grab(win, "4d-settings-timing.png")
    # كارت الشبكة: عنوان الوسيط + العنوان الفعلي
    for area in win.settings_page.findChildren(type(win.history_area)):
        bar = area.verticalScrollBar()
        bar.setValue(int(bar.maximum() * 0.5))
    grab(win, "4f-settings-network.png")
    # كارت «يشتغل مع الويندوز» كامل مع سطر الحالة والمسار
    for area in win.settings_page.findChildren(type(win.history_area)):
        bar = area.verticalScrollBar()
        bar.setValue(bar.maximum())
    grab(win, "4e-settings-autostart.png")

    pv = PreviewDialog(store.get("9001:441"), None)
    pv.resize(580, 780)
    grab(pv, "7-preview.png")

    dlg = ChecklistDialog(settings, worker, None)
    dlg.resize(600, 660)
    dlg._on_check(worker.check_result)
    grab(dlg, "5-check-not-connected.png")

    worker.check_result = {
        "token": {"ok": True, "state": "ok",
                  "text": "التوكن شغّال ✓ — البوت @multaqa_pub_bot"},
        "connection": {"ok": True, "state": "ok", "text": "البوت مربوط بحسابك ✓"},
        "channel": {"ok": True, "state": "ok", "text": "البوت يقدر ينشر بالقناة ✓"},
    }
    dlg2 = ChecklistDialog(settings, worker, None)
    dlg2.resize(600, 660)
    dlg2._on_check(worker.check_result)
    grab(dlg2, "6-check-ready.png")


if __name__ == "__main__":
    main()
