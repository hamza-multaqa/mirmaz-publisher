# -*- coding: utf-8 -*-
"""النافذة الرئيسية: شريط جانبي + لوحة تحكم + المنشورات الواردة + السجل."""
from __future__ import annotations

import time
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit, QScrollArea,
                               QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from .. import update
from ..config import Settings
from ..paths import APP_TITLE, APP_VERSION, assets_dir
from ..queue_reason import destination_warning, summarize, why_waiting
from ..store import FAILED, HELD, IGNORED, SENT, UNKNOWN, Store
from ..update_thread import UpdateThread
from .checklist import ChecklistDialog
from .settings_page import SettingsPage
from .theme import C, paint_glow
from .widgets import (Chip, ElidedLabel, StatusDot, brand, button, card, h1, h2, muted,
                      nav_button, stat_card, sub)

def _due_text(due_at) -> str:
    """نص العدّاد التنازلي للمنشور المؤجّل."""
    if not due_at:
        return ""
    try:
        left = int(due_at) - int(time.time())
    except Exception:
        return ""
    if left <= 0:
        return "وقت التأخير خلص — راح ينشر هلّق."
    m, sec = divmod(left, 60)
    if m >= 60:
        h, m = divmod(m, 60)
        return "ينشر بعد %d ساعة و%d دقيقة" % (h, m)
    if m and not sec:
        return "ينشر بعد " + _mins(m)
    if m:
        return "ينشر بعد %s و%d ثانية" % (_mins(m), sec)
    return "ينشر بعد %d ثانية" % sec


def _mins(m: int) -> str:
    if m == 1:
        return "دقيقة"
    if m == 2:
        return "دقيقتين"
    if m <= 10:
        return "%d دقايق" % m
    return "%d دقيقة" % m


STATUS_AR = {
    HELD: ("بالانتظار", "warn"),
    SENT: ("اننشر", "ok"),
    FAILED: ("فشل", "err"),
    IGNORED: ("متجاهَل", "muted"),
    UNKNOWN: ("غير مؤكد", "warn"),
    "sending": ("جاري النشر", "accent"),
}

NAV = ("لوحة التحكم", "المنشورات الواردة", "السجل", "الإعدادات")


def _short(text: str, n: int = 160) -> str:
    t = " ".join((text or "").split())
    if len(t) <= n:
        return t
    cut = t[:n]
    if " " in cut[40:]:
        cut = cut[: cut.rfind(" ")]
    return cut + "…"


def _when(value: str, with_day: bool = True) -> str:
    try:
        d = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
        return d.strftime("%d/%m · %H:%M" if with_day else "%H:%M")
    except Exception:
        return value or ""


class ItemDialog(QDialog):
    def __init__(self, row: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("تفاصيل المنشور")
        self.setMinimumSize(560, 700)
        self.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)
        st, tone = STATUS_AR.get(row.get("status", ""), ("—", "muted"))
        head = QHBoxLayout()
        head.addWidget(h2(_when(row.get("arrived_at", ""))))
        head.addStretch(1)
        head.addWidget(Chip(st, tone))
        lay.addLayout(head)
        if row.get("error"):
            lbl = muted("الخطأ: " + row["error"])
            lbl.setStyleSheet("color:%s;" % C["err"])
            lay.addWidget(lbl)
        path = row.get("media_path")
        if path:
            img = QLabel()
            img.setAlignment(Qt.AlignCenter)
            pm = QPixmap(path)
            if not pm.isNull():
                img.setPixmap(pm.scaled(500, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                lay.addWidget(img)
        txt = QPlainTextEdit()
        txt.setReadOnly(True)
        txt.setPlainText(row.get("text_final") or "")
        lay.addWidget(txt, 1)
        rowb = QHBoxLayout()
        rowb.addStretch(1)
        b = button("سكّر", "primary")
        b.clicked.connect(self.accept)
        rowb.addWidget(b)
        lay.addLayout(rowb)


class PreviewDialog(QDialog):
    """معاينة المنشور بحجمه الكامل — الصورة والنص مثل ما راح يطلعون بالقناة."""

    def __init__(self, row: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("معاينة المنشور")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumSize(520, 620)
        self.resize(580, 780)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.addWidget(h2("معاينة المنشور — مثل ما يطلع بالقناة"))
        head.addStretch(1)
        st, tone = STATUS_AR.get(row.get("status", ""), ("—", "muted"))
        head.addWidget(Chip(st, tone), 0, Qt.AlignTop)
        lay.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 6, 0)
        il.setSpacing(0)
        post = QFrame()
        post.setProperty("role", "soft")
        pl = QVBoxLayout(post)
        pl.setContentsMargins(10, 10, 10, 12)
        pl.setSpacing(8)
        path = row.get("media_path") or ""
        pm = QPixmap(path) if path else QPixmap()
        if not pm.isNull():
            img = QLabel()
            img.setAlignment(Qt.AlignCenter)
            img.setPixmap(pm.scaled(460, 360, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            pl.addWidget(img)
        else:
            pl.addWidget(muted("هذا المنشور بلا صورة."))
        txt = QLabel(row.get("text_final") or "بلا نص")
        txt.setWordWrap(True)
        txt.setTextInteractionFlags(Qt.TextSelectableByMouse)
        txt.setStyleSheet("font-size:16px;")
        pl.addWidget(txt)
        il.addWidget(post)
        il.addStretch(1)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)

        foot = QHBoxLayout()
        note = _when(row.get("arrived_at", "")) + "  ·  " + (row.get("source_label") or "")
        foot.addWidget(muted(note), 1)
        close = button("سكّر", "primary")
        close.clicked.connect(self.accept)
        foot.addWidget(close)
        lay.addLayout(foot)


class MainWindow(QWidget):
    def __init__(self, settings: Settings, store: Store, worker, handoff_error: str = ""):
        super().__init__()
        self.settings = settings
        self.handoff_error = handoff_error
        self.update_worker = None
        self.update_ready = None
        self.update_status = ""
        self.store = store
        self.worker = worker
        self._current_key = None
        self._me = ""
        self._channel = ""
        self._detail = ""
        self._checklist = None
        self.setWindowTitle(APP_TITLE)
        self.setMinimumSize(1000, 680)
        self.resize(1140, 780)
        self.setLayoutDirection(Qt.RightToLeft)
        self._build()
        self._wire()
        self.refresh()
        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(1000)
        self._tick_timer.timeout.connect(self._tick)
        self._tick_timer.start()
        # فحص التحديث بعد ما تطلع النافذة — ما يعطّل الفتح أبداً
        QTimer.singleShot(4000, self.check_updates_quietly)
        if self.handoff_error:
            self._set_status("error", self.handoff_error)

    def paintEvent(self, ev) -> None:
        super().paintEvent(ev)
        paint_glow(self)

    # ------------------------------------------------------------------
    # البناء
    # ------------------------------------------------------------------
    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(16)
        root.addWidget(self._build_rail())
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_dashboard())
        self.stack.addWidget(self._build_incoming())
        self.stack.addWidget(self._build_history())
        self.settings_page = SettingsPage(
            self.settings, self.worker, on_saved=self._on_settings_saved,
            on_check=self.open_checklist, store=self.store,
            on_update_check=self.start_update_check,
            on_update_restart=self.restart_for_update,
        )
        self.stack.addWidget(self.settings_page)
        root.addWidget(self.stack, 1)
        self._set_page(0)

    def _build_rail(self) -> QWidget:
        rail = QFrame()
        rail.setProperty("role", "rail")
        rail.setFixedWidth(252)
        rl = QVBoxLayout(rail)
        rl.setContentsMargins(16, 18, 16, 16)
        rl.setSpacing(7)

        logo = QLabel()
        pm = QPixmap(str(assets_dir() / "logo.png"))
        if not pm.isNull():
            logo.setPixmap(pm.scaled(62, 62, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo.setAlignment(Qt.AlignCenter)
        rl.addWidget(logo)
        t = brand(APP_TITLE)
        t.setAlignment(Qt.AlignCenter)
        rl.addWidget(t)
        s = sub("MULTAQA PUBLISHER")
        s.setAlignment(Qt.AlignCenter)
        rl.addWidget(s)
        rl.addSpacing(14)

        self.nav = []
        for i, label in enumerate(NAV):
            b = nav_button(label)
            b.clicked.connect(lambda _=False, idx=i: self._set_page(idx))
            rl.addWidget(b)
            self.nav.append(b)
        rl.addStretch(1)

        box = QFrame()
        box.setProperty("role", "soft")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 12, 14, 12)
        bl.setSpacing(5)
        row = QHBoxLayout()
        self.dot = StatusDot()
        row.addWidget(self.dot)
        self.lbl_rail_status = QLabel("غير متصل")
        self.lbl_rail_status.setStyleSheet("font-weight:bold; font-size:15px;")
        row.addWidget(self.lbl_rail_status, 1)
        bl.addLayout(row)
        self.lbl_rail_detail = muted("—")
        bl.addWidget(self.lbl_rail_detail)
        rl.addWidget(box)
        ver = muted(APP_VERSION)
        ver.setAlignment(Qt.AlignCenter)
        rl.addWidget(ver)
        return rail

    def _build_dashboard(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        head = QHBoxLayout()
        head.setContentsMargins(0, 2, 0, 0)
        head.addWidget(h1("لوحة التحكم"))
        head.addStretch(1)
        self.chip_pending = Chip("ماكو شي بالانتظار", "muted")
        head.addWidget(self.chip_pending, 0, Qt.AlignTop)
        lay.addLayout(head)

        status = card(shadow=False)
        sl = QVBoxLayout(status)
        sl.setContentsMargins(18, 15, 18, 15)
        sl.setSpacing(6)
        row = QHBoxLayout()
        self.dot_dash = StatusDot()
        row.addWidget(self.dot_dash)
        self.lbl_dash_status = QLabel("غير متصل")
        self.lbl_dash_status.setStyleSheet("font-weight:bold; font-size:17px;")
        row.addWidget(self.lbl_dash_status)
        row.addStretch(1)
        self.btn_check = button("فحص الإعداد", "ghost")
        row.addWidget(self.btn_check)
        sl.addLayout(row)
        self.lbl_dash_detail = muted("—")
        sl.addWidget(self.lbl_dash_detail)
        lay.addWidget(status)

        stats = QHBoxLayout()
        stats.setSpacing(12)
        self.stat_widgets = {}
        for key, cap in (("pending", "بالانتظار"), ("sent", "اننشر"),
                         ("failed", "فشل"), ("today", "وصل اليوم")):
            tone = {"pending": C["accent"], "sent": C["ok"], "failed": C["err"],
                    "today": C["text"]}[key]
            w, num = stat_card("0", cap, tone)
            self.stat_widgets[key] = num
            stats.addWidget(w, 1)
        lay.addLayout(stats)

        dest = card(shadow=False)
        dl = QVBoxLayout(dest)
        dl.setContentsMargins(18, 15, 18, 15)
        dl.setSpacing(8)
        dl.addWidget(h2("وين يروح المنشور؟"))
        drow = QHBoxLayout()
        self.btn_dest_me = button("أرسلها إليّ", "primary")
        self.btn_dest_ch = button("القناة", "ghost")
        drow.addWidget(self.btn_dest_me)
        drow.addWidget(self.btn_dest_ch)
        drow.addStretch(1)
        dl.addLayout(drow)
        self.lbl_dest = QLabel("")
        self.lbl_dest.setWordWrap(True)
        self.lbl_dest.setStyleSheet("font-weight:bold; font-size:15px;")
        dl.addWidget(self.lbl_dest)
        dl.addStretch(1)

        recent = card(shadow=False)
        rll = QVBoxLayout(recent)
        rll.setContentsMargins(18, 15, 18, 15)
        rll.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(h2("آخر منشور واصل"))
        top.addStretch(1)
        self.lbl_recent_time = muted("")
        top.addWidget(self.lbl_recent_time)
        rll.addLayout(top)
        self.lbl_recent_body = QLabel("بعد ما يجي أول منشور من مرمزان راح يظهر هنا.")
        self.lbl_recent_body.setWordWrap(True)
        rll.addWidget(self.lbl_recent_body)
        brow = QHBoxLayout()
        brow.addStretch(1)
        self.btn_open_recent = button("افتح المنشورات الواردة", "ghost")
        brow.addWidget(self.btn_open_recent)
        rll.addLayout(brow)
        rll.addStretch(1)

        pair = QHBoxLayout()
        pair.setSpacing(14)
        pair.addWidget(dest, 1)
        pair.addWidget(recent, 1)
        lay.addLayout(pair)

        log_card = card(shadow=False)
        lgl = QVBoxLayout(log_card)
        lgl.setContentsMargins(18, 15, 18, 15)
        lgl.setSpacing(10)
        lgtop = QHBoxLayout()
        lgtop.addWidget(h2("آخر المنشورات"))
        lgtop.addStretch(1)
        self.btn_open_log = button("افتح السجل", "ghost")
        lgtop.addWidget(self.btn_open_log)
        lgl.addLayout(lgtop)
        self.recent_box = QVBoxLayout()
        self.recent_box.setSpacing(9)
        lgl.addLayout(self.recent_box)
        lay.addWidget(log_card, 1)
        lay.addStretch(0)
        return page

    def _build_incoming(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        head = QHBoxLayout()
        head.setContentsMargins(0, 2, 0, 0)
        head.addWidget(h1("المنشورات الواردة"))
        head.addStretch(1)
        self.chip_inbox = Chip("—", "muted")
        head.addWidget(self.chip_inbox, 0, Qt.AlignTop)
        lay.addLayout(head)

        # سطر «ليش ما انشر شي»: يشرح حالة الطابور كلها بجملة وحدة، وبيه زر إذا الحل بضغطة
        why = QHBoxLayout()
        why.setSpacing(8)
        self.lbl_why_all = QLabel("")
        self.lbl_why_all.setWordWrap(True)
        self.lbl_why_all.setStyleSheet("color:%s; font-size:15px;" % C["warn"])
        self.lbl_why_all.hide()
        why.addWidget(self.lbl_why_all, 1)
        self.btn_auto_on = button("شغّل النشر التلقائي", "primary")
        self.btn_auto_on.clicked.connect(self._turn_auto_on)
        self.btn_auto_on.hide()
        why.addWidget(self.btn_auto_on, 0)
        self.btn_to_channel = button("حوّلها للقناة", "primary")
        self.btn_to_channel.clicked.connect(lambda: self._set_dest(False))
        self.btn_to_channel.hide()
        why.addWidget(self.btn_to_channel, 0)
        lay.addLayout(why)

        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)

        self.lst = QListWidget()
        self.lst.setProperty("role", "inbox")
        self.lst.setMinimumWidth(250)
        self.lst.setMaximumWidth(340)
        self.lst.setWordWrap(True)
        self.lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lst.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.lst.currentItemChanged.connect(self._on_pick)
        split.addWidget(self.lst)

        detail = QWidget()
        dl = QVBoxLayout(detail)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(10)
        c = card(shadow=False)
        cl = QVBoxLayout(c)
        cl.setContentsMargins(18, 15, 18, 15)
        cl.setSpacing(8)
        top = QHBoxLayout()
        self.lbl_meta = muted("اختار منشور من القائمة")
        top.addWidget(self.lbl_meta, 1)
        self.chip_composed = Chip("بلوك التعريف مضاف من عندنا", "warn")
        self.chip_composed.setToolTip(
            "المنشور ما كان بيه سطور معرّف/رقم، فزدنا البلوك بنهايته. "
            "هذا تنبيه بس — ما يمنع النشر التلقائي."
        )
        self.chip_composed.hide()
        top.addWidget(self.chip_composed, 0, Qt.AlignTop)
        self.chip_review = Chip("ما عرفت أضيف بلوكنا — راجعه", "err")
        self.chip_review.hide()
        top.addWidget(self.chip_review, 0, Qt.AlignTop)
        self.chip_status = Chip("—", "muted")
        top.addWidget(self.chip_status, 0, Qt.AlignTop)
        cl.addLayout(top)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.img = QLabel()
        self.img.setAlignment(Qt.AlignCenter)
        self.img.setFixedSize(170, 200)
        self.img.setStyleSheet(
            "QLabel { background:%s; border:1px solid %s; border-radius:12px; }"
            % (C["inset"], C["edge"])
        )
        body.addWidget(self.img, 0, Qt.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addWidget(muted("النص النهائي (تقدر تعدّله قبل الإرسال)"))
        self.txt_final = QPlainTextEdit()
        self.txt_final.setLayoutDirection(Qt.RightToLeft)
        self.txt_final.setMinimumHeight(210)
        texts.addWidget(self.txt_final, 1)
        body.addLayout(texts, 1)
        cl.addLayout(body)

        self.lbl_orig = muted("")
        cl.addWidget(self.lbl_orig)
        self.lbl_due = QLabel("")
        self.lbl_due.setWordWrap(True)
        self.lbl_due.setStyleSheet("color:%s; font-weight:bold; font-size:15px;" % C["warn"])
        self.lbl_due.hide()
        cl.addWidget(self.lbl_due)
        self.btn_orig = button("شوف النص الأصلي", "ghost")
        acts = QHBoxLayout()
        self.btn_send = button("أرسل المنشور", "primary")
        self.btn_preview = button("معاينة", "ghost")
        self.btn_preview.setToolTip("يفتح المنشور بحجمه الكامل — الصورة والنص مثل ما راح يطلعون بالقناة")
        self.btn_ignore = button("تجاهل", "ghost")
        acts.addWidget(self.btn_send, 2)
        acts.addWidget(self.btn_preview, 1)
        acts.addWidget(self.btn_ignore, 1)
        acts.addWidget(self.btn_orig, 1)
        cl.addLayout(acts)
        dl.addWidget(c, 1)
        split.addWidget(detail)
        split.setSizes([300, 700])
        lay.addWidget(split, 1)
        return page

    def _build_history(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        head = QHBoxLayout()
        head.setContentsMargins(0, 2, 0, 0)
        head.addWidget(h1("السجل"))
        head.addStretch(1)
        self.chip_hist = Chip("—", "muted")
        head.addWidget(self.chip_hist, 0, Qt.AlignTop)
        lay.addLayout(head)
        self.history_area = QScrollArea()
        self.history_area.setWidgetResizable(True)
        self.history_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        hl = QVBoxLayout(inner)
        hl.setContentsMargins(0, 0, 6, 0)
        hl.setSpacing(8)
        hl.addStretch(1)
        self.history_area.setWidget(inner)
        self.history_area._lay = hl  # type: ignore[attr-defined]
        lay.addWidget(self.history_area, 1)
        return page

    # ------------------------------------------------------------------
    # الربط
    # ------------------------------------------------------------------
    def _wire(self) -> None:
        w = self.worker
        w.sig_state.connect(self._on_state)
        w.sig_error.connect(self._on_error)
        w.sig_me.connect(self._on_me)
        w.sig_channel.connect(self._on_channel)
        w.sig_conn.connect(self._on_conn)
        w.sig_item.connect(self._on_item)
        w.sig_post.connect(self._on_post)
        w.sig_check.connect(self._on_check)
        w.sig_source.connect(self._on_source)
        w.sig_unknown.connect(self._on_unknown)
        w.sig_net.connect(self.settings_page.on_net)
        self.btn_check.clicked.connect(self.open_checklist)
        self.btn_send.clicked.connect(self._send_current)
        self.btn_ignore.clicked.connect(self._ignore_current)
        self.btn_orig.clicked.connect(self._toggle_orig)
        self.btn_preview.clicked.connect(self._preview_current)
        self.btn_dest_me.clicked.connect(lambda: self._set_dest(True))
        self.btn_dest_ch.clicked.connect(lambda: self._set_dest(False))
        self.btn_open_recent.clicked.connect(lambda: self._set_page(1))
        self.btn_open_log.clicked.connect(lambda: self._set_page(2))
        self._showing_orig = False

    def _set_page(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        for i, b in enumerate(self.nav):
            b.setChecked(i == idx)
        if idx == 1:
            self.refresh_inbox()

    # ------------------------------------------------------------------
    # الحالة
    # ------------------------------------------------------------------
    def _set_status(self, state: str, detail: str) -> None:
        self.dot.set_state(state)
        self.dot_dash.set_state(state)
        text = {"online": "متصل", "offline": "غير متصل", "connecting": "جاري الاتصال",
                "catching": "جاري الجلب", "error": "خطأ"}.get(state, state)
        self.lbl_rail_status.setText(text)
        self.lbl_dash_status.setText(text)
        if detail:
            self._detail = detail
        self.lbl_rail_detail.setText(self._detail or "—")
        parts = [self._detail]
        if self._me:
            parts.append("البوت " + self._me)
        if self._channel:
            parts.append("القناة " + self._channel)
        self.lbl_dash_detail.setText("  ·  ".join(p for p in parts if p) or "—")

    def _on_state(self, state: str, detail: str) -> None:
        self._set_status(state, detail)

    def _on_error(self, msg: str) -> None:
        self._set_status("error", "⚠ " + msg)

    def _on_me(self, name: str) -> None:
        self._me = name or ""
        self._set_status("online", "")

    def _on_channel(self, name: str) -> None:
        self._channel = name or ""
        self._set_status("online", "")

    def _on_conn(self, state: str, text: str) -> None:
        if state == "ok":
            self._set_status("online", text)

    def _on_source(self, name: str) -> None:
        self._source = name

    def _on_unknown(self, info: dict) -> None:
        who = info.get("name") or ""
        user = info.get("username") or ""
        label = ("%s (@%s)" % (who, user)) if who and user else (user or who or "حساب")
        self._set_status(
            "online",
            "وصل منشور من %s — مو مسجّل كمصدر. ضيفه من الإعدادات ← محادثات شافها البوت." % label,
        )
        try:
            self.settings_page._rebuild_seen()
        except Exception:
            pass

    def _on_item(self, data: dict) -> None:
        self.refresh()
        if data.get("edited_source"):
            return
        if data.get("needs_review"):
            self._set_status(
                "online",
                "وصل منشور ما عرفت أضيفله بلوكنا — ناطرك تراجعه بالمنشورات الواردة.",
            )
        else:
            self._set_status("online", "وصل منشور جديد — ناطرك بالمنشورات الواردة.")

    def _on_post(self, result: dict) -> None:
        if result.get("status") == SENT:
            dest = result.get("destination") or self.settings.destination_label()
            self._set_status("online", "تم الإرسال ✓ — " + str(dest))
        else:
            self._set_status("error", "فشل النشر: " + (result.get("error") or ""))
        self.btn_send.setEnabled(True)
        self.btn_send.setText("أرسل المنشور")
        self.refresh()
        self._update_due()

    def _on_check(self, result: dict) -> None:
        self.settings_page.set_check(result)
        token = result.get("token") or {}
        conn = result.get("connection") or {}
        chan = result.get("channel") or {}
        bad = [x for x in (token, conn, chan) if not x.get("ok")]
        if not bad:
            self._set_status("online", "كل شي جاهز ✓")
        else:
            self._set_status("error", bad[0].get("text") or "في شي ناقص.")

    def _on_settings_saved(self) -> None:
        self.worker.refresh()
        self._apply_dest()
        self._set_status("connecting", "جاري الاتصال من جديد…")

    # ------------------------------------------------------------------
    # الوجهة
    # ------------------------------------------------------------------
    def _dest_note(self) -> str:
        if self.settings.send_to_me:
            return "المنشور الجاهز يوصلك أنت (بمحادثة البوت) — القناة ما ينلها شي."
        return "راح ينشر بقناة: " + (self.settings.target_label() or "ما مختارة")

    def _apply_dest(self) -> None:
        me = self.settings.send_to_me
        self.btn_dest_me.setProperty("role", "primary" if me else "ghost")
        self.btn_dest_ch.setProperty("role", "ghost" if me else "primary")
        for b in (self.btn_dest_me, self.btn_dest_ch):
            b.style().unpolish(b)
            b.style().polish(b)
        self.lbl_dest.setText(self._dest_note())
        self.btn_send.setText("أرسل إليّ" if me else "انشر بالقناة")

    def _set_dest(self, to_me: bool) -> None:
        self.settings.send_to_me = to_me
        self.settings.save()
        self._apply_dest()
        self._update_why_banner(self.store.stats().get(HELD, 0))

    # ------------------------------------------------------------------
    # المنشورات
    # ------------------------------------------------------------------
    def _current_row(self):
        if not self._current_key:
            return None
        return self.store.get(self._current_key)

    def _on_pick(self, item, prev=None) -> None:
        if item is None:
            return
        self._save_pending_edit()
        key = item.data(Qt.UserRole)
        self._current_key = key
        row = self.store.get(key) or {}
        st, tone = STATUS_AR.get(row.get("status", ""), ("—", "muted"))
        self.chip_status.setText(st)
        self.chip_status.set_tone(tone)
        self.lbl_meta.setText("%s  ·  %s" % (_when(row.get("arrived_at", "")),
                                             row.get("source_label") or "مرمزان"))
        self.chip_composed.setVisible(bool(row.get("composed")) and not row.get("needs_review"))
        self.chip_review.setVisible(bool(row.get("needs_review")))
        self.txt_final.setPlainText(row.get("text_final") or "")
        self._orig_text = row.get("text_original") or ""
        self._showing_orig = False
        self.btn_orig.setText("شوف النص الأصلي")
        path = row.get("media_path")
        pm = QPixmap(path) if path else QPixmap()
        if not pm.isNull():
            self.img.setPixmap(pm.scaled(166, 196, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.img.setText("")
        else:
            self.img.setPixmap(QPixmap())
            self.img.setText("بلا صورة")
        if row.get("error"):
            self.lbl_orig.setText("ملاحظة: " + row["error"])
        else:
            self.lbl_orig.setText("")
        self._update_due()
        self.btn_send.setEnabled(row.get("status") != SENT)

    def _preview_current(self) -> None:
        """يفتح المنشور الحالي بحجمه الكامل."""
        row = self._current_row()
        if not row:
            return
        self._save_pending_edit()
        row = self._current_row()
        if row:
            PreviewDialog(row, self).exec()

    def _update_due(self) -> None:
        """سبب انتظار المنشور على بطاقته: البرنامج يشرح نفسه بلا ما يفتح لوق."""
        row = self._current_row() or {}
        reason = why_waiting(row, self.settings)
        text = _due_text(row.get("due_at"))
        if reason:
            self.lbl_due.setText("⏳ " + reason)
            self.lbl_due.show()
        elif text:
            self.lbl_due.setText(text)
            self.lbl_due.show()
        else:
            self.lbl_due.hide()

    def _tick(self) -> None:
        """كل ثانية: احفظ أي تعديل بالسطر، وحدّث عدّاد التأخير."""
        self._save_pending_edit()
        self._update_due()

    def _save_pending_edit(self) -> None:
        """إذا عدّل النص وانتقل لمنشور ثاني، التعديل ما يضيع."""
        row = self._current_row()
        if not row or self._showing_orig:
            return
        text = self.txt_final.toPlainText()
        if text.strip() and text != (row.get("text_final") or ""):
            self.store.update_text(row["key"], text)

    def _toggle_orig(self) -> None:
        self._showing_orig = not self._showing_orig
        self.btn_orig.setText("رجّع النص النهائي" if self._showing_orig else "شوف النص الأصلي")
        if self._showing_orig:
            self.txt_final.setPlainText(getattr(self, "_orig_text", "") or "")
        else:
            row = self._current_row() or {}
            self.txt_final.setPlainText(row.get("text_final") or "")

    def _send_current(self) -> None:
        row = self._current_row()
        if not row:
            return
        if self._showing_orig:
            self._toggle_orig()
        edited = self.txt_final.toPlainText()
        if edited.strip() and edited != (row.get("text_final") or ""):
            self.store.update_text(row["key"], edited)
        self.btn_send.setEnabled(False)
        self.btn_send.setText("جاري الإرسال…")
        self._set_status("online", "ناطر رد تليكرام…")
        self.worker.publish(row["key"], manual=True)

    def _ignore_current(self) -> None:
        row = self._current_row()
        if not row:
            return
        self.store.set_status(row["key"], IGNORED)
        self.refresh()

    # ------------------------------------------------------------------
    # التحديث
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        st = self.store.stats()
        held = st.get(HELD, 0)
        failed = st.get(FAILED, 0) + st.get(UNKNOWN, 0)
        self.stat_widgets["pending"].setText(str(held))
        self.stat_widgets["sent"].setText(str(st.get(SENT, 0)))
        self.stat_widgets["failed"].setText(str(failed))
        self.stat_widgets["today"].setText(str(self.store.count_today()))
        if held:
            self.chip_pending.setText("%d بالانتظار" % held)
            self.chip_pending.set_tone("warn")
        elif failed:
            self.chip_pending.setText("%d فشل" % failed)
            self.chip_pending.set_tone("err")
        else:
            self.chip_pending.setText("ماكو شي بالانتظار")
            self.chip_pending.set_tone("muted")
        self.nav[1].setText(NAV[1] + (" (%d)" % held if held else ""))
        self.chip_inbox.setText("%d بالانتظار" % held if held else "ماكو جديد")
        self.chip_inbox.set_tone("warn" if held else "muted")
        self._update_why_banner(held)
        self._apply_dest()
        last = self.store.items(limit=1)
        if last:
            row = last[0]
            self.lbl_recent_time.setText(_when(row.get("arrived_at", "")))
            self.lbl_recent_body.setText(_short(row.get("text_final") or "", 220))
        self._fill_recent()
        self.refresh_inbox()
        self._fill_history([r for r in self.store.items(limit=120)
                            if r.get("status") != HELD])

    def _update_why_banner(self, held: int = 0) -> None:
        """جملة وحدة تحت عنوان الصفحة: ليش المنشورات واقفة."""
        warn, warn_action = destination_warning(self.settings)
        if warn:
            # الوجهة «أرسل إليّ» أخطر من أي سبب ثاني: ما راح ينزل شي بالقناة
            self.lbl_why_all.setText("⚠ " + warn)
            self.lbl_why_all.show()
            self.btn_auto_on.hide()
            self.btn_to_channel.show()
            return
        self.btn_to_channel.hide()
        try:
            text, action = summarize(self.store.pending(), self.settings)
        except Exception:
            text, action = "", ""
        if not held or not text:
            self.lbl_why_all.hide()
            self.btn_auto_on.hide()
            return
        self.lbl_why_all.setText("⏳ " + text)
        self.lbl_why_all.show()
        self.btn_auto_on.setVisible(action == "auto_on")

    def _turn_auto_on(self) -> None:
        """ضغطة وحدة: شغّل النشر التلقائي وحدّث كل شي."""
        self.settings.auto_publish = True
        self.settings.save()
        act = getattr(self, "act_auto", None)
        if act is not None:
            act.setText("النشر التلقائي: شغّال")
        self._set_status("online", "النشر التلقائي صار شغّال — المنشورات راح تنزل بوقتها.")
        try:
            self.worker.replan()
        except Exception:
            pass
        self.refresh()

    def set_auto_action(self, action) -> None:
        """من النافذة الرئيسية: عنصر القائمة حتى يبقى نصه مطابق للحالة."""
        self.act_auto = action

    def _fill_recent(self) -> None:
        """آخر المنشورات بلوحة التحكم — قراءة بس، نفس بيانات السجل."""
        while self.recent_box.count():
            item = self.recent_box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        rows = [r for r in self.store.items(limit=14) if r.get("status") != HELD][:4]
        if not rows:
            lbl = muted("بعد ما ينشر أول منشور راح يطلع هنا.")
            self.recent_box.addWidget(lbl)
            return
        for row in rows:
            line = QWidget()
            ll = QHBoxLayout(line)
            ll.setContentsMargins(0, 0, 0, 0)
            ll.setSpacing(10)
            st, tone = STATUS_AR.get(row.get("status", ""), ("—", "muted"))
            body = ElidedLabel(row.get("text_final") or "بلا نص")
            ll.addWidget(body, 1)
            ll.addWidget(Chip(st, tone), 0, Qt.AlignVCenter)
            when = QLabel(_when(row.get("arrived_at", "")))
            when.setStyleSheet("color:%s; font-size:14px;" % C["muted"])
            ll.addWidget(when, 0, Qt.AlignVCenter)
            self.recent_box.addWidget(line)

    def refresh_inbox(self) -> None:
        rows = self.store.pending()
        keep = self._current_key
        self.lst.blockSignals(True)
        self.lst.clear()
        for row in rows:
            st, _tone = STATUS_AR.get(row.get("status", ""), ("—", "muted"))
            mark = " · راجعه" if row.get("needs_review") else (" · من عندنا" if row.get("composed") else "")
            label = "%s\n%s · %s%s" % (
                _short(row.get("text_final") or "بلا نص", 46),
                _when(row.get("arrived_at", "")), st, mark,
            )
            item = QListWidgetItem(label)
            item.setTextAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
            item.setData(Qt.UserRole, row.get("key"))
            self.lst.addItem(item)
            if row.get("key") == keep:
                self.lst.setCurrentItem(item)
        self.lst.blockSignals(False)
        if self.lst.count() and self.lst.currentItem() is None:
            self.lst.setCurrentRow(0)
        elif not self.lst.count():
            self._current_key = None
            self.chip_status.setText("—")
            self.lbl_meta.setText(self._empty_note())
            self.txt_final.setPlainText("")
            self.img.setPixmap(QPixmap())
            self.img.setText("—")

    def _empty_note(self) -> str:
        """ليش الطابور فاضي — حتى ما يظن إنها خربانة."""
        last = self.store.items(limit=1)
        if not last:
            return ("ماكو منشورات بالانتظار — وما وصل أي منشور بعد. أول ما يوصل منشور من "
                    "مرمزان راح يظهر هنا بالصورة والنص.")
        when = _when(last[0].get("arrived_at", ""))
        if self.store.stats().get(SENT):
            return ("ماكو منشورات بالانتظار — آخر منشور وصل %s واننشر لحاله. تلگى كل "
                    "المنشورات بصفحة «السجل»، وكل واحد بيه زر «معاينة»." % when)
        return "ماكو منشورات بالانتظار — آخر منشور وصل %s." % when

    def _clear_history(self) -> None:
        lay = self.history_area._lay  # type: ignore[attr-defined]
        while lay.count() > 1:
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _fill_history(self, rows) -> None:
        self._clear_history()
        lay = self.history_area._lay  # type: ignore[attr-defined]
        self.chip_hist.setText("%d منشور" % len(rows) if rows else "فارغ")
        self.chip_hist.set_tone("muted")
        if not rows:
            w = QWidget()
            wl = QVBoxLayout(w)
            wl.setContentsMargins(6, 26, 6, 26)
            lbl = muted("بعد ما ينشر أول منشور، راح يظهر هنا مع الوقت والحالة.")
            lbl.setAlignment(Qt.AlignCenter)
            wl.addWidget(lbl)
            lay.insertWidget(lay.count() - 1, w)
            return
        for row in rows:
            lay.insertWidget(lay.count() - 1, self._history_row(row))

    def _history_row(self, row: dict) -> QWidget:
        f = card(shadow=False)
        lay = QVBoxLayout(f)
        lay.setContentsMargins(16, 13, 16, 13)
        lay.setSpacing(6)
        top = QHBoxLayout()
        when = QLabel(_when(row.get("arrived_at") or ""))
        when.setStyleSheet("color:%s; font-size:14px;" % C["muted"])
        top.addWidget(when)
        top.addStretch(1)
        st, tone = STATUS_AR.get(row.get("status", ""), ("—", "muted"))
        top.addWidget(Chip(st, tone))
        lay.addLayout(top)
        body = QLabel(_short(row.get("text_final") or "", 130))
        body.setWordWrap(True)
        lay.addWidget(body)
        if row.get("needs_review"):
            note = muted("ما عرفت أضيف بلوكنا لهذا المنشور — راجعه بنفسك.")
            note.setStyleSheet("color:%s; font-size:13px;" % C["err"])
            lay.addWidget(note)
        elif row.get("composed"):
            note = muted("بلوك التعريف من عندنا — دقّق النص قبل النشر.")
            note.setStyleSheet("color:%s; font-size:13px;" % C["warn"])
            lay.addWidget(note)
        if row.get("error"):
            err = muted(_short(row["error"], 90))
            err.setStyleSheet("color:%s; font-size:13px;" % C["err"])
            lay.addWidget(err)
        rowb = QHBoxLayout()
        rowb.addStretch(1)
        pv = button("معاينة", "ghost")
        pv.clicked.connect(lambda _=0, r=row: PreviewDialog(r, self).exec())
        rowb.addWidget(pv)
        b = button("التفاصيل", "ghost")
        b.clicked.connect(lambda _=0, r=row: ItemDialog(r, self).exec())
        rowb.addWidget(b)
        lay.addLayout(rowb)
        return f

    # ------------------------------------------------------------------
    def open_checklist(self) -> None:
        dlg = ChecklistDialog(self.settings, self.worker, self)
        dlg.exec()
        self.refresh()
        self.worker.refresh()

    # ------------------------------------------------------------------
    # التحديث
    # ------------------------------------------------------------------
    def check_updates_quietly(self) -> None:
        """الفحص الصامت عند الفتح: بلا رسائل، وإذا ماكو نت ما يصير شي."""
        self.start_update_check(speak=False)

    def start_update_check(self, speak: bool = True) -> None:
        """يسأل ملف التحديث بخيط منفصل — الزر يستدعيه بنفس الطريقة."""
        if self.update_worker is not None and self.update_worker.isRunning():
            if speak:
                self._say_update("جاري التحقق…")
            return
        if self.update_ready:
            if speak:
                self._say_update("نسخة %s جاهزة — اضغط «أعد التشغيل للتحديث»."
                                 % self.update_ready.get("version", ""))
            return
        if speak:
            self._say_update("جاري التحقق من التحديثات…")
        worker = UpdateThread(update.DEFAULT_MANIFEST_URL, APP_VERSION,
                              self.settings.proxy_config(), self)
        worker.state.connect(self._say_update)
        worker.ready.connect(self._update_downloaded)
        worker.failed.connect(self._update_failed)
        worker.finished.connect(self._update_worker_done)
        self.update_worker = worker
        worker.start()

    def _update_worker_done(self) -> None:
        worker, self.update_worker = self.update_worker, None
        if worker is not None:
            worker.deleteLater()

    def _say_update(self, text: str) -> None:
        self.update_status = text or ""
        try:
            self.settings_page.set_update(self.update_status, bool(self.update_ready))
        except RuntimeError:
            pass

    def _update_failed(self, message: str) -> None:
        """فحص ما جاب نسخة جديدة: البرنامج يكمل شغله، وupdate.log يقول السبب."""
        self._say_update(message)

    def _update_downloaded(self, release: dict) -> None:
        """نسخة متحققة على القرص. ما نبدّل شي هلّق: الفتحة الجاية تاخذها."""
        self.update_ready = release
        update.prune_versions(keep=2, running=update.running_exe())
        self._say_update("نسخة %s نزلت — اضغط «أعد التشغيل للتحديث» وتشتغل النسخة "
                         "الجديدة (إعداداتك ومنشوراتك تبقى مثل ما هي)."
                         % release.get("version", ""))

    def restart_for_update(self) -> None:
        """يسكّر وي فتح النسخة الجديدة اللي نزلت."""
        if not self.update_ready:
            return
        if update.running_exe() is None:
            self._say_update("هذا تشغيل من الكود — التبديل يصير بس على نسخة الـEXE.")
            return
        if not update.handoff_if_newer(APP_VERSION):
            self._say_update(update.LAST_ERROR or "ما قدرنا نفتح النسخة الجديدة.")
            return
        self._quit_for_update()

    def _quit_for_update(self) -> None:
        try:
            self.worker.stop()
        except Exception:
            pass
        from PySide6.QtWidgets import QApplication
        QApplication.instance().quit()

    def closeEvent(self, ev) -> None:  # noqa: N802
        ev.ignore()
        self.hide()
