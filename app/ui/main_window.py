# -*- coding: utf-8 -*-
"""النافذة الرئيسية: الحالة + المنشور اللي ينتظر + السجل."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
                               QScrollArea, QStackedWidget, QTabWidget, QVBoxLayout, QWidget)

from ..config import Settings
from ..paths import APP_TITLE
from ..store import FAILED, HELD, IGNORED, SENT, UNKNOWN, Store
from .icons import gear_icon
from .preview_dialog import PreviewDialog
from .settings_dialog import SettingsDialog
from .theme import C
from .widgets import (Chip, Separator, StatusDot, ToggleSwitch, button, card, h1, h2, muted)

STATUS_AR = {
    HELD: ("بالانتظار", "warn"),
    SENT: ("اننشر", "ok"),
    FAILED: ("فشل", "err"),
    IGNORED: ("متجاهَل", "muted"),
    UNKNOWN: ("غير مؤكد", "warn"),
    "sending": ("جاري النشر", "accent"),
}


def _short(text: str, n: int = 150) -> str:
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
        self.setMinimumSize(520, 680)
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
                img.setPixmap(pm.scaled(470, 280, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                lay.addWidget(img)
        txt = QPlainTextEdit()
        txt.setReadOnly(True)
        txt.setPlainText(row.get("text_final") or "")
        lay.addWidget(txt, 1)
        b = button("سكّر", "primary")
        b.clicked.connect(self.accept)
        rowb = QHBoxLayout()
        rowb.addStretch(1)
        rowb.addWidget(b)
        lay.addLayout(rowb)


class MainWindow(QWidget):
    def __init__(self, settings: Settings, store: Store, worker):
        super().__init__()
        self.settings = settings
        self.store = store
        self.worker = worker
        self.preview = None
        self._row = None
        self._me = ""
        self._source_name = ""
        self.setWindowTitle(APP_TITLE)
        self.setMinimumSize(540, 760)
        self.resize(560, 800)
        self.setLayoutDirection(Qt.RightToLeft)
        self._build()
        self._wire()
        self._apply_dest()
        self.refresh()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 12)
        root.setSpacing(10)

        head = QHBoxLayout()
        head.addWidget(h1(APP_TITLE))
        head.addStretch(1)
        self.btn_settings = button("", "ghost")
        self.btn_settings.setIcon(gear_icon(C["text"]))
        self.btn_settings.setFixedWidth(44)
        self.btn_settings.setToolTip("الإعدادات")
        head.addWidget(self.btn_settings)
        root.addLayout(head)

        status = card()
        sl = QVBoxLayout(status)
        sl.setContentsMargins(16, 13, 16, 13)
        sl.setSpacing(6)
        r = QHBoxLayout()
        self.dot = StatusDot()
        r.addWidget(self.dot)
        self.lbl_status = QLabel("غير متصل")
        self.lbl_status.setStyleSheet("font-weight:bold; font-size:14px;")
        r.addWidget(self.lbl_status)
        r.addStretch(1)
        self.chip_pending = Chip("ماكو شي بالانتظار", "muted")
        r.addWidget(self.chip_pending)
        sl.addLayout(r)
        self.lbl_detail = muted("—")
        sl.addWidget(self.lbl_detail)
        drow = QHBoxLayout()
        drow.setSpacing(6)
        self.btn_dest_me = button("أرسلها إليّ", "primary")
        self.btn_dest_ch = button("القناة", "ghost")
        self.btn_dest_me.setCheckable(True)
        self.btn_dest_ch.setCheckable(True)
        drow.addWidget(self.btn_dest_me)
        drow.addWidget(self.btn_dest_ch)
        drow.addStretch(1)
        sl.addLayout(drow)
        self.lbl_dest = QLabel("")
        self.lbl_dest.setWordWrap(True)
        self.lbl_dest.setStyleSheet("font-weight:bold; font-size:13px;")
        sl.addWidget(self.lbl_dest)
        self.lbl_source = muted("")
        self.lbl_source.hide()
        root.addWidget(status)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        # --- صفحة المنشور
        page = QWidget()
        pl = QVBoxLayout(page)
        pl.setContentsMargins(0, 8, 0, 0)
        pl.setSpacing(10)

        self.post_card = card()
        cl = QVBoxLayout(self.post_card)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(8)
        top = QHBoxLayout()
        self.lbl_post_title = QLabel("منشور جديد من مرمزان")
        self.lbl_post_title.setStyleSheet("font-weight:bold; font-size:14px;")
        top.addWidget(self.lbl_post_title)
        top.addStretch(1)
        self.lbl_post_time = muted("")
        top.addWidget(self.lbl_post_time)
        cl.addLayout(top)

        body = QHBoxLayout()
        body.setSpacing(10)
        self.img = QLabel()
        self.img.setAlignment(Qt.AlignCenter)
        self.img.setFixedSize(150, 174)
        self.img.setStyleSheet(
            "QLabel { background:%s; border:1px solid %s; border-radius:12px; }"
            % (C["inset"], C["edge"])
        )
        body.addWidget(self.img, 0, Qt.AlignTop)
        self.txt = QPlainTextEdit()
        self.txt.setReadOnly(True)
        self.txt.setLayoutDirection(Qt.RightToLeft)
        self.txt.setFixedHeight(210)
        body.addWidget(self.txt, 1)
        cl.addLayout(body)

        acts = QHBoxLayout()
        self.btn_publish = button("أرسل المنشور إليّ", "primary")
        self.btn_ignore = button("تجاهل", "ghost")
        self.btn_orig = button("النص الأصلي", "ghost")
        acts.addWidget(self.btn_publish, 2)
        acts.addWidget(self.btn_ignore, 1)
        acts.addWidget(self.btn_orig, 1)
        cl.addLayout(acts)
        self.lbl_more = muted("")
        cl.addWidget(self.lbl_more)
        pl.addWidget(self.post_card)

        self.empty_card = card()
        el = QVBoxLayout(self.empty_card)
        el.setContentsMargins(16, 26, 16, 26)
        el.setSpacing(6)
        lbl = QLabel("ماكو منشور بالانتظار")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet("font-weight:bold; font-size:15px;")
        el.addWidget(lbl)
        note = muted("أي منشور يجي من مرمزان راح يظهر هنا، بالصورة والنص الجاهز، قبل ما ينشر.")
        note.setAlignment(Qt.AlignCenter)
        el.addWidget(note)
        pl.addWidget(self.empty_card)

        auto = card()
        al = QHBoxLayout(auto)
        al.setContentsMargins(16, 11, 16, 11)
        al.setSpacing(10)
        self.lbl_auto = muted("")
        self.lbl_auto.setWordWrap(True)
        al.addWidget(self.lbl_auto, 1)
        self.sw_auto = ToggleSwitch(self.settings.auto_publish)
        al.addWidget(self.sw_auto, 0, Qt.AlignTop)
        pl.addWidget(auto)
        pl.addStretch(1)

        self.tabs.addTab(page, "المنشور")

        # --- صفحة السجل
        self.history_area = QScrollArea()
        self.history_area.setWidgetResizable(True)
        self.history_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        hl = QVBoxLayout(inner)
        hl.setContentsMargins(0, 8, 0, 8)
        hl.setSpacing(8)
        hl.addStretch(1)
        self.history_area.setWidget(inner)
        self.history_area._lay = hl  # type: ignore[attr-defined]
        self.tabs.addTab(self.history_area, "السجل")

        root.addWidget(Separator())
        foot = QHBoxLayout()
        self.btn_test = button("اختبار النشر", "ghost")
        foot.addWidget(self.btn_test)
        self.lbl_target = muted("القناة: —")
        foot.addWidget(self.lbl_target, 1)
        self.lbl_values = muted("")
        foot.addWidget(self.lbl_values)
        root.addLayout(foot)
        self._update_footer()

    # -- الوجهة ----------------------------------------------------------
    def _dest_line(self) -> str:
        if self.settings.send_to_me:
            return "الوجهة: أرسلها إليّ — القناة ما تنلمس."
        return "الوجهة: القناة — " + (self.settings.target_label() or "ما مختارة")

    def _publish_text(self) -> str:
        return "أرسل المنشور إليّ" if self.settings.send_to_me else "انشر بالقناة"

    def _apply_dest(self) -> None:
        me = self.settings.send_to_me
        self.btn_dest_me.setProperty("role", "primary" if me else "ghost")
        self.btn_dest_ch.setProperty("role", "ghost" if me else "primary")
        for b in (self.btn_dest_me, self.btn_dest_ch):
            b.style().unpolish(b)
            b.style().polish(b)
        if me:
            self.lbl_dest.setText(
                "المنشورات راح تجيك أنت بس (رسائلك المحفوظة). القناة ما ينلها شي."
            )
        else:
            self.lbl_dest.setText(
                "راح ينشر بقناة: " + (self.settings.target_label() or "ما مختارة قناة بعد.")
            )
        self.btn_publish.setText(self._publish_text())
        self._update_footer()

    def _set_dest(self, to_me: bool) -> None:
        if not to_me and not self.settings.target_label():
            self.lbl_detail.setText("ما مختارة قناة — اختارها من الإعدادات أول.")
            self._open_settings()
            self._apply_dest()
            return
        self.settings.send_to_me = to_me
        self.settings.save()
        self._apply_dest()

    def _wire(self) -> None:
        w = self.worker
        w.sig_state.connect(self._on_state)
        w.sig_me.connect(self._on_me)
        w.sig_source.connect(self._on_source)
        w.sig_item.connect(self._on_item)
        w.sig_post.connect(self._on_post)
        w.sig_error.connect(self._on_error)
        w.sig_preview.connect(self._on_preview)
        self.btn_settings.clicked.connect(self._open_settings)
        self.btn_test.clicked.connect(self._test)
        self.btn_publish.clicked.connect(self._publish_current)
        self.btn_ignore.clicked.connect(self._ignore_current)
        self.btn_orig.clicked.connect(self._toggle_orig)
        self.sw_auto.toggled.connect(self._toggle_auto)
        self.btn_dest_me.clicked.connect(lambda: self._set_dest(True))
        self.btn_dest_ch.clicked.connect(lambda: self._set_dest(False))
        self._showing_orig = False

    # ------------------------------------------------------------------
    def _update_footer(self) -> None:
        self.lbl_values.setText(
            "%s  ·  %s" % (self.settings.handle or "—", self.settings.whatsapp or "—")
        )
        self.lbl_target.setText(self._dest_line())
        self.lbl_auto.setText(
            "النشر التلقائي شغّال — كل منشور ينشر لحاله (للوجهة اللي فوق)." if self.settings.auto_publish
            else "النشر التلقائي مطفأ — كل منشور ينتظر ضغطتك."
        )

    def _on_state(self, state: str, detail: str) -> None:
        self.dot.set_state(state)
        text = {"online": "متصل", "offline": "غير متصل",
                "connecting": "جاري الاتصال", "need_login": "ما مسجّل دخول",
                "need_code": "ناطر الكود", "need_password": "ناطر الباسورد",
                "catching": "جاري الجلب", "error": "خطأ"}.get(state, state)
        self.lbl_status.setText(text)
        if detail:
            self.lbl_detail.setText(detail)

    def _on_me(self, name: str) -> None:
        self._me = name
        self._compose_detail()

    def _on_source(self, name: str) -> None:
        self._source_name = name
        self._compose_detail()

    def _compose_detail(self) -> None:
        parts = []
        if self._me:
            parts.append("متصل كـ " + self._me)
        parts.append("المصدر: " + (self._source_name or (self.settings.source or "—").lstrip("@")))
        self.lbl_detail.setText("  ·  ".join(parts))

    def _on_error(self, msg: str) -> None:
        self.lbl_detail.setText("⚠ " + msg)
        self.btn_test.setEnabled(True)

    def _on_item(self, data: dict) -> None:
        self.tabs.setCurrentIndex(0)
        self.lbl_detail.setText("وصل منشور جديد — ناطرك.")
        self.refresh()

    def _on_post(self, result: dict) -> None:
        if self.preview is not None and self.preview.isVisible():
            self.preview.on_result(result)
        if result.get("status") == "sent":
            self.lbl_detail.setText(
                "تم الإرسال إليك ✓" if self.settings.send_to_me else "تم النشر بالقناة ✓"
            )
        else:
            self.lbl_detail.setText("فشل النشر: " + (result.get("error") or ""))
        self.refresh()

    def _on_preview(self, data: dict) -> None:
        self.btn_test.setEnabled(True)
        dlg = PreviewDialog(data, self._dest_line(), self)
        dlg.publish_requested.connect(
            lambda d: self.worker.publish(d["key"], int(d["msg_id"]), manual=True)
        )
        dlg.finished.connect(lambda _=0: setattr(self, "preview", None))
        self.preview = dlg
        dlg.show()
        dlg.raise_()

    # ------------------------------------------------------------------
    def _test(self) -> None:
        self.btn_test.setEnabled(False)
        self.lbl_detail.setText("جاري جلب آخر منشور من المصدر…")
        self.worker.load_last_post()

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.settings, self.worker, self)
        code = dlg.exec()
        if code == 1:
            self.settings.save()
            self.worker.set_settings(self.settings)
            from .. import autostart

            autostart.set_enabled(self.settings.autostart)
            self.sw_auto.setChecked(self.settings.auto_publish)
            self._update_footer()
            self.refresh()
        elif code == 2:
            self.refresh()

    def _toggle_auto(self, value: bool) -> None:
        if value and not self.settings.auto_publish:
            ok = QMessageBox.question(
                self, "تشغيل النشر التلقائي",
                "من هسه، كل منشور يجي من مرمزان راح ينشر بالقناة لحاله، "
                "بدون ما تشوفه وتوافق عليه.\n\nمتأكد تريد تشغّله؟",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if ok != QMessageBox.Yes:
                self.sw_auto.setChecked(False)
                return
        self.settings.auto_publish = value
        self.settings.save()
        self._update_footer()
        self.lbl_detail.setText(
            "النشر التلقائي شغّال." if value else "النشر التلقائي مطفأ — كل شي ينتظرك."
        )

    def _publish_current(self) -> None:
        if not self._row:
            return
        self.btn_publish.setEnabled(False)
        self.btn_publish.setText("جاري الإرسال…")
        self.lbl_detail.setText("ناطر رد تليكرام…")
        self.worker.publish(self._row["key"], int(self._row["msg_id"]), manual=True)

    def _ignore_current(self) -> None:
        if not self._row:
            return
        self.store.set_status(self._row["key"], IGNORED)
        self.refresh()

    def _toggle_orig(self) -> None:
        if not self._row:
            return
        self._showing_orig = not self._showing_orig
        self.btn_orig.setText("النص النهائي" if self._showing_orig else "النص الأصلي")
        self.txt.setPlainText(
            (self._row.get("text_original") if self._showing_orig else self._row.get("text_final")) or ""
        )

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        pending = self.store.pending()
        items = self.store.items(limit=120)
        held = [r for r in pending if r.get("status") == HELD]
        failed = [r for r in pending if r.get("status") != HELD]
        n = len(held) + len(failed)
        if held:
            self.chip_pending.setText("%d بالانتظار" % len(held))
            self.chip_pending.set_tone("warn")
        elif failed:
            self.chip_pending.setText("%d فشل" % len(failed))
            self.chip_pending.set_tone("err")
        else:
            self.chip_pending.setText("ماكو شي بالانتظار")
            self.chip_pending.set_tone("muted")
        self.tabs.setTabText(0, "المنشور" if len(held) <= 1 else "المنشور (%d)" % len(held))

        self._row = (held + failed)[0] if (held or failed) else None
        has = self._row is not None
        self.post_card.setVisible(has)
        self.empty_card.setVisible(not has)
        if has:
            row = self._row
            self._showing_orig = False
            self.btn_orig.setText("النص الأصلي")
            self.lbl_post_time.setText(_when(row.get("arrived_at", "")))
            self.lbl_post_title.setText(
                "منشور جديد من " + (row.get("source_label") or "مرمزان")
            )
            self.txt.setPlainText(row.get("text_final") or "")
            self.btn_publish.setEnabled(True)
            self.btn_publish.setText(self._publish_text())
            path = row.get("media_path")
            pm = QPixmap(path) if path else QPixmap()
            if not pm.isNull():
                self.img.setPixmap(pm.scaled(146, 170, Qt.KeepAspectRatio,
                                             Qt.SmoothTransformation))
                self.img.setText("")
            else:
                self.img.setPixmap(QPixmap())
                self.img.setText("الصورة مو محمّلة")
            if row.get("status") == FAILED and row.get("error"):
                self.lbl_more.setText("آخر محاولة فشلت: " + _short(row["error"], 90))
            elif len(held) > 1:
                self.lbl_more.setText("وبعد هذا عندك %d منشور غير هذا." % (len(held) - 1))
            else:
                self.lbl_more.setText("")

        self._fill_history([r for r in items if r.get("status") != HELD])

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
        self.tabs.setTabText(1, "السجل (%d)" % len(rows) if rows else "السجل")
        if not rows:
            w = QWidget()
            wl = QVBoxLayout(w)
            wl.setContentsMargins(6, 22, 6, 22)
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
        lay.setContentsMargins(14, 11, 14, 11)
        lay.setSpacing(6)
        top = QHBoxLayout()
        when = QLabel(_when(row.get("arrived_at") or ""))
        when.setStyleSheet("color:%s; font-family:'Cairo'; font-size:12px;" % C["muted"])
        top.addWidget(when)
        top.addStretch(1)
        st, tone = STATUS_AR.get(row.get("status", ""), ("—", "muted"))
        top.addWidget(Chip(st, tone))
        lay.addLayout(top)
        body = QLabel(_short(row.get("text_final") or "", 120))
        body.setWordWrap(True)
        lay.addWidget(body)
        if row.get("error"):
            err = muted(_short(row["error"], 80))
            err.setStyleSheet("color:%s; font-size:11px;" % C["err"])
            lay.addWidget(err)
        rowb = QHBoxLayout()
        rowb.addStretch(1)
        b = button("التفاصيل", "ghost")
        b.clicked.connect(lambda _=0, r=row: ItemDialog(r, self).exec())
        rowb.addWidget(b)
        lay.addLayout(rowb)
        return f

    def closeEvent(self, ev) -> None:  # noqa: N802
        ev.ignore()
        self.hide()
