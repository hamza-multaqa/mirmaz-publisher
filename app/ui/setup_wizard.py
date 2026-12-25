# -*- coding: utf-8 -*-
"""شاشة الربط الأولى: بيانات الحساب + الكود، بعدها القناة."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QStackedWidget, QVBoxLayout,
                               QWidget)

from ..config import DEFAULT_HANDLE, DEFAULT_SOURCE, DEFAULT_WHATSAPP, Settings, Source
from ..paths import APP_TITLE
from .theme import C, fam
from .widgets import Chip, Separator, button, card, h1, h2, muted


class SetupWizard(QDialog):
    finished_ok = Signal()

    def __init__(self, settings: Settings, worker, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.worker = worker
        self.channels = []
        self._logged_in = False
        self.setWindowTitle(APP_TITLE + " — الربط")
        self.setMinimumSize(500, 640)
        self.resize(540, 700)
        self.setLayoutDirection(Qt.RightToLeft)
        self._build()
        self._wire()
        self._sync()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 14)
        root.setSpacing(12)

        head = QHBoxLayout()
        head.addWidget(h1("ربط التطبيق بحسابك"))
        head.addStretch(1)
        self.step_chip = Chip("الخطوة ١ من ٢", "accent")
        head.addWidget(self.step_chip, 0, Qt.AlignTop)
        root.addLayout(head)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.stack.addWidget(self._page_connect())
        self.stack.addWidget(self._page_channel())

        self.hint = muted("")
        root.addWidget(self.hint)

        foot = QHBoxLayout()
        self.btn_back = button("رجوع", "ghost")
        self.btn_next = button("التالي: القناة", "primary")
        foot.addWidget(self.btn_back)
        foot.addStretch(1)
        foot.addWidget(self.btn_next)
        root.addLayout(foot)

        self.btn_back.clicked.connect(self._back)
        self.btn_next.clicked.connect(self._next)

    # -- صفحة الربط ------------------------------------------------------
    def _page_connect(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        note = card()
        nl = QVBoxLayout(note)
        nl.setContentsMargins(16, 13, 16, 13)
        nl.setSpacing(6)
        t = QLabel("شنو راح يقدر يسوي بعد الدخول؟")
        t.setStyleSheet("font-weight:bold; color:%s;" % C["accent"])
        nl.addWidget(t)
        for line in [
            "يقرأ رسائلك الخاصة اللي تجي من حساب مرمزان التجاري.",
            "يجهّز المنشور ويوصلك أنت أول — القناة بس إذا اخترتها انت.",
            "ما يقدر يقرأ أو يرسل شي ثاني، وكل شي يبقى على جهازك.",
        ]:
            row = QHBoxLayout()
            dot = QLabel("•")
            dot.setStyleSheet("color:%s; font-weight:bold;" % C["accent"])
            lbl = QLabel(line)
            lbl.setWordWrap(True)
            row.addWidget(dot, 0, Qt.AlignTop)
            row.addWidget(lbl, 1)
            nl.addLayout(row)
        lay.addWidget(note)

        c = card()
        cl = QVBoxLayout(c)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(8)
        cl.addWidget(h2("بيانات تطبيقك على تليكرام"))
        cl.addWidget(muted("من my.telegram.org ← API development tools."))
        form = QFormLayout()
        form.setSpacing(8)
        self.in_api_id = QLineEdit()
        self.in_api_id.setPlaceholderText("12345678")
        self.in_api_id.setLayoutDirection(Qt.LeftToRight)
        self.in_api_hash = QLineEdit()
        self.in_api_hash.setPlaceholderText("32 حرف")
        self.in_api_hash.setLayoutDirection(Qt.LeftToRight)
        self.in_phone = QLineEdit()
        self.in_phone.setPlaceholderText("+9647XXXXXXXXX")
        self.in_phone.setLayoutDirection(Qt.LeftToRight)
        form.addRow(muted("api_id"), self.in_api_id)
        form.addRow(muted("api_hash"), self.in_api_hash)
        form.addRow(muted("رقم الهاتف"), self.in_phone)
        cl.addLayout(form)
        self.btn_send_code = button("أرسل الكود", "primary")
        cl.addWidget(self.btn_send_code)

        self.box_code = QWidget()
        bl = QVBoxLayout(self.box_code)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(6)
        self.lbl_code = muted("الكود وصل بتطبيق تليكرام — اكتبه هنا:")
        bl.addWidget(self.lbl_code)
        self.in_code = QLineEdit()
        self.in_code.setPlaceholderText("12345")
        self.in_code.setLayoutDirection(Qt.LeftToRight)
        self.in_code.setMaxLength(12)
        bl.addWidget(self.in_code)
        self.lbl_pw = muted("باسورد التحقق بخطوتين:")
        self.in_pw = QLineEdit()
        self.in_pw.setEchoMode(QLineEdit.Password)
        self.in_pw.setLayoutDirection(Qt.LeftToRight)
        self.lbl_pw.hide()
        self.in_pw.hide()
        bl.addWidget(self.lbl_pw)
        bl.addWidget(self.in_pw)
        self.btn_confirm = button("تأكيد الكود", "primary")
        bl.addWidget(self.btn_confirm)
        self.btn_resend = button("أرسل الكود مرة ثانية", "ghost")
        self.btn_resend.hide()
        bl.addWidget(self.btn_resend)
        self.box_code.hide()
        cl.addWidget(self.box_code)
        lay.addWidget(c)
        lay.addStretch(1)
        return w

    # -- صفحة القناة ------------------------------------------------------
    def _page_channel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        c = card()
        cl = QVBoxLayout(c)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(8)
        row = QHBoxLayout()
        row.addWidget(h2("وين ننشر؟"))
        row.addStretch(1)
        self.btn_refresh = button("تحديث", "ghost")
        row.addWidget(self.btn_refresh)
        cl.addLayout(row)
        cl.addWidget(muted("هذي القنوات اللي أنت أدمن بيها. اختار قناة المكتبة."))
        self.lst = QListWidget()
        self.lst.setMinimumHeight(150)
        self.lst.setStyleSheet(
            "QListWidget { background:%s; border:1px solid %s; border-radius:10px; padding:6px; }"
            "QListWidget::item { padding:9px 10px; border-radius:8px; }"
            "QListWidget::item:selected { background:%s; color:#FFFFFF; }"
            % (C["inset"], C["edge"], C["brand"])
        )
        cl.addWidget(self.lst)
        lay.addWidget(c)

        c2 = card()
        c2l = QVBoxLayout(c2)
        c2l.setContentsMargins(16, 14, 16, 14)
        c2l.setSpacing(8)
        c2l.addWidget(h2("بيانات المكتبة"))
        c2l.addWidget(muted("تنكتب بالنص بدل الفراغات. تقدر تغيّرها بعدين من الإعدادات."))
        f2 = QFormLayout()
        f2.setSpacing(8)
        self.in_handle = QLineEdit(self.settings.handle or DEFAULT_HANDLE)
        self.in_handle.setLayoutDirection(Qt.LeftToRight)
        self.in_wa = QLineEdit(self.settings.whatsapp or DEFAULT_WHATSAPP)
        self.in_wa.setLayoutDirection(Qt.LeftToRight)
        f2.addRow(muted("معرّف تليكرام"), self.in_handle)
        f2.addRow(muted("رقم واتساب"), self.in_wa)
        c2l.addLayout(f2)
        lay.addWidget(c2)
        lay.addStretch(1)
        return w

    # ------------------------------------------------------------------
    def _wire(self) -> None:
        w = self.worker
        w.sig_state.connect(self._on_state)
        w.sig_error.connect(self._on_error)
        w.sig_login_ok.connect(self._on_login)
        w.sig_channels.connect(self._on_channels)
        self.btn_send_code.clicked.connect(self._send_code)
        self.btn_resend.clicked.connect(self._send_code)
        self.btn_confirm.clicked.connect(self._confirm)
        self.btn_refresh.clicked.connect(self.worker.refresh_channels)

    def _on_state(self, state: str, detail: str) -> None:
        if state == "need_code":
            self.box_code.show()
            self.btn_send_code.hide()
            self.btn_resend.show()
            self.hint.setText(detail or "انرسل الكود.")
            self.in_code.setFocus()
        elif state == "need_password":
            self.lbl_pw.show()
            self.in_pw.show()
            self.in_pw.setFocus()
            self.hint.setText("الحساب عليه تحقق بخطوتين — اكتب الباسورد.")
        elif state == "connecting":
            self.hint.setText(detail)
        elif state == "need_login" and detail:
            self.hint.setText(detail)

    def _on_error(self, msg: str) -> None:
        self.hint.setText("⚠ " + msg)
        self.btn_send_code.setEnabled(True)

    def _on_login(self, name: str) -> None:
        self._logged_in = True
        self.box_code.hide()
        self.hint.setText("تم الدخول: " + name + " ✓")
        self.btn_next.setEnabled(True)

    def _on_channels(self, channels) -> None:
        self.channels = channels
        self.lst.clear()
        for ch in channels:
            label = ch["title"] + ("  ·  @" + ch["username"] if ch.get("username") else "")
            item = QListWidgetItem(label)
            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            item.setData(Qt.UserRole, ch)
            self.lst.addItem(item)
            if self.settings.target_id and ch["id"] == self.settings.target_id:
                self.lst.setCurrentItem(item)
        if not channels:
            self.hint.setText("ما لكيت قنوات أنت أدمن بيها. تأكد إنك منشئ القناة أو أدمن.")

    # -- أزرار -----------------------------------------------------------
    def _send_code(self) -> None:
        api_id_txt = self.in_api_id.text().strip()
        if not api_id_txt.isdigit():
            self.hint.setText("⚠ api_id أرقام فقط.")
            return
        if len(self.in_api_hash.text().strip()) < 20:
            self.hint.setText("⚠ api_hash ناقص — انسخه كامل من my.telegram.org.")
            return
        phone = self.in_phone.text().strip().replace(" ", "")
        if len(phone) < 8:
            self.hint.setText("⚠ اكتب رقمك مع رمز الدولة، مثل +9647XXXXXXXXX")
            return
        self.settings.api_id = int(api_id_txt)
        self.settings.api_hash = self.in_api_hash.text().strip()
        self.settings.phone = phone
        self.settings.save()
        self.hint.setText("جاري إرسال الكود…")
        self.btn_send_code.setEnabled(False)
        self.worker.request_code(self.settings.api_id, self.settings.api_hash, phone)

    def _confirm(self) -> None:
        pw = self.in_pw.text()
        if self.in_pw.isVisible() and pw:
            self.worker.submit_password(pw)
            return
        code = self.in_code.text().strip()
        if not code:
            self.hint.setText("⚠ اكتب الكود.")
            return
        self.worker.submit_code(code)

    def _sync(self) -> None:
        idx = self.stack.currentIndex()
        self.step_chip.setText("الخطوة %d من ٢ — %s" % (idx + 1, "ربط الحساب" if idx == 0 else "القناة"))
        self.btn_back.setEnabled(idx > 0)
        self.btn_next.setText("التالي: القناة" if idx == 0 else "خلّص الإعداد")
        self.btn_next.setEnabled(self._logged_in if idx == 0 else True)

    def _back(self) -> None:
        if self.stack.currentIndex() > 0:
            self.stack.setCurrentIndex(0)
            self._sync()

    def _next(self) -> None:
        idx = self.stack.currentIndex()
        if idx == 0:
            if not self._logged_in:
                self.hint.setText("⚠ لازم تدخل بحسابك أول.")
                return
            self.stack.setCurrentIndex(1)
            self._sync()
            self.worker.refresh_channels()
            return
        item = self.lst.currentItem()
        if item is None:
            self.hint.setText("⚠ اختار القناة أول.")
            return
        ch = item.data(Qt.UserRole)
        self.settings.target_id = int(ch["id"])
        self.settings.target_title = ch["title"]
        self.settings.target_username = ch.get("username", "")
        self.settings.handle = self.in_handle.text().strip() or DEFAULT_HANDLE
        self.settings.whatsapp = self.in_wa.text().strip() or DEFAULT_WHATSAPP
        if not self.settings.sources:
            self.settings.sources = [Source(key=DEFAULT_SOURCE)]
        self.settings.setup_done = True
        self.settings.auto_publish = False
        self.settings.save()
        self.worker.set_settings(self.settings)
        self.finished_ok.emit()
        self.accept()

    def prefill(self) -> None:
        if self.settings.api_id:
            self.in_api_id.setText(str(self.settings.api_id))
        if self.settings.api_hash:
            self.in_api_hash.setText(self.settings.api_hash)
        if self.settings.phone:
            self.in_phone.setText(self.settings.phone)
