# -*- coding: utf-8 -*-
"""سكربت تطوير: يرسم شاشات التطبيق كصور (بدون تليكرام)."""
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

from app.caption import build_caption  # noqa: E402
from app.config import Settings  # noqa: E402
from app.store import Store  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.preview_dialog import PreviewDialog  # noqa: E402
from app.ui.settings_dialog import SettingsDialog  # noqa: E402
from app.ui.setup_wizard import SetupWizard  # noqa: E402
from app.ui.theme import apply_theme  # noqa: E402

OUT = Path("/workspace/shots")
OUT.mkdir(exist_ok=True)


class FakeWorker(QObject):
    sig_state = Signal(str, str)
    sig_code_sent = Signal(str)
    sig_need_password = Signal()
    sig_login_ok = Signal(str)
    sig_error = Signal(str)
    sig_channels = Signal(list)
    sig_item = Signal(dict)
    sig_post = Signal(dict)
    sig_preview = Signal(dict)
    sig_source = Signal(str)
    sig_me = Signal(str)

    def request_code(self, *a):
        pass

    def submit_code(self, *a):
        pass

    def submit_password(self, *a):
        pass

    def refresh_channels(self):
        self.sig_channels.emit([
            {"id": 123, "title": "مكتبة الملتقى / الموصلي", "username": "mlq_tb", "broadcast": True},
            {"id": 456, "title": "ملازم المرحلة السادسة", "username": "", "broadcast": True},
            {"id": 789, "title": "عروض المكتبة", "username": "mlq_offers", "broadcast": True},
        ])

    def load_last_post(self):
        pass

    def publish(self, *a, **k):
        pass

    def set_settings(self, *a):
        pass

    def logout(self):
        pass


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


def media_copy() -> str:
    from PIL import Image

    d = Path(os.environ["APPDATA"]) / "MultaqaPublisher" / "media"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "post.jpg"
    im = Image.open("/downloads/IMG_9270-692bdb1f-e7d76e2e.jpg")
    im.crop((95, 300, 735, 1010)).save(p, quality=90)
    return str(p)


def grab(w, name: str, delay_events: int = 6) -> None:
    app = QApplication.instance()
    w.show()
    for _ in range(delay_events):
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
    settings.api_id = 20405123
    settings.api_hash = "9f2c8a7d4b6e1c3a5f8d2b7c4e9a1d6f"
    settings.phone = "+9647712345678"
    settings.target_id = 123
    settings.target_title = "مكتبة الملتقى / الموصلي"
    settings.target_username = "mlq_tb"
    settings.setup_done = True

    (Path(os.environ["APPDATA"]) / "MultaqaPublisher").mkdir(parents=True, exist_ok=True)
    store = Store(Path(os.environ["APPDATA"]) / "MultaqaPublisher" / "shots.db")
    store.clear_all()
    img = media_copy()
    final = build_caption(SRC, settings.handle, settings.whatsapp)
    store.add("9001:441", 9001, 441, SRC, final, status="held",
              source_key="@Mirmaz_Commercial", source_label="مرمزان التجاري")
    store.set_media("9001:441", img)
    old = build_caption(
        "كورس ثاني لمادة الكيمياء ويه الأستاذ علي.\n\nللحجز والاستفسار:\n"
        "📱 معرّف تليكرام المكتبة:\n📱 رقم واتساب المكتبة:\n\n#مرمزان",
        settings.handle, settings.whatsapp,
    )
    store.add("9001:430", 9001, 430, "x", old, status="sent", source_label="مرمزان التجاري")
    store.finish("9001:430", "sent", posted_msg_id=11223)
    store.add("9001:418", 9001, 418, "x", old, status="failed", source_label="مرمزان التجاري")
    store.finish("9001:418", "failed", error="تليكرام طلب انتظار 34 ثانية قبل المحاولة.")
    store.add("9001:405", 9001, 405, "x", old, status="sent", source_label="مرمزان التجاري")
    store.finish("9001:405", "sent", posted_msg_id=11200)

    worker = FakeWorker()
    win = MainWindow(settings, store, worker)
    win.resize(560, 800)
    worker.sig_state.emit("online", "متصل كـ حمزة الموصلي (@mlq_tb)")
    win.refresh()
    grab(win, "2-main.png")

    # السجل
    win.tabs.setCurrentIndex(1)
    grab(win, "4-history.png")

    # شاشة الربط
    wiz = SetupWizard(settings, worker)
    wiz.prefill()
    wiz.resize(540, 700)
    wiz._on_state("need_code", "انرسل الكود على حسابك.")
    wiz.in_code.setText("42718")
    grab(wiz, "1-connect.png")

    # شاشة القناة
    wiz._logged_in = True
    wiz.stack.setCurrentIndex(1)
    wiz._sync()
    worker.sig_channels.emit([
        {"id": 123, "title": "مكتبة الملتقى / الموصلي", "username": "mlq_tb", "broadcast": True},
        {"id": 456, "title": "ملازم المرحلة السادسة", "username": "", "broadcast": True},
        {"id": 789, "title": "عروض المكتبة", "username": "mlq_offers", "broadcast": True},
    ])
    wiz.lst.setCurrentRow(0)
    grab(wiz, "5-channel.png")

    # الإعدادات
    st = SettingsDialog(settings, worker)
    st.resize(560, 740)
    grab(st, "3-settings.png")


if __name__ == "__main__":
    main()
