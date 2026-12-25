# -*- coding: utf-8 -*-
"""الإعدادات + اختيار القناة."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QScrollArea, QWidget,
                               QListWidget, QListWidgetItem, QMessageBox, QVBoxLayout)

from ..config import DEFAULT_HANDLE, DEFAULT_SOURCE, DEFAULT_WHATSAPP, Settings, Source
from ..paths import APP_TITLE, APP_VERSION
from .theme import C
from .widgets import Separator, ToggleSwitch, button, card, h1, h2, muted


class ChannelDialog(QDialog):
    def __init__(self, settings: Settings, worker, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.worker = worker
        self.chosen = None
        self.setWindowTitle("اختيار القناة")
        self.setMinimumSize(480, 520)
        self.setLayoutDirection(Qt.RightToLeft)
        self._build()
        worker.sig_channels.connect(self._on_channels)
        worker.refresh_channels()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(h2("القنوات اللي أنت أدمن بيها"))
        head.addStretch(1)
        self.btn_refresh = button("تحديث", "ghost")
        head.addWidget(self.btn_refresh)
        lay.addLayout(head)
        lay.addWidget(muted("اختار قناة المكتبة. التطبيق ينشر بيها بس."))
        self.lst = QListWidget()
        self.lst.setStyleSheet(
            "QListWidget { background:%s; border:1px solid %s; border-radius:10px; padding:6px; }"
            "QListWidget::item { padding:10px; border-radius:8px; }"
            "QListWidget::item:selected { background:%s; color:#fff; }"
            % (C["inset"], C["edge"], C["brand"])
        )
        lay.addWidget(self.lst, 1)
        foot = QHBoxLayout()
        self.btn_cancel = button("إلغاء", "ghost")
        self.btn_ok = button("اختار", "primary")
        foot.addWidget(self.btn_cancel)
        foot.addStretch(1)
        foot.addWidget(self.btn_ok)
        lay.addLayout(foot)
        self.btn_refresh.clicked.connect(self.worker.refresh_channels)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_ok.clicked.connect(self._ok)

    def _on_channels(self, channels) -> None:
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
            item = QListWidgetItem("ماكو قنوات. تأكد إنك أدمن بقناة، وبعدها اضغط تحديث.")
            item.setFlags(Qt.NoItemFlags)
            self.lst.addItem(item)

    def _ok(self) -> None:
        item = self.lst.currentItem()
        if item is None or item.data(Qt.UserRole) is None:
            return
        self.chosen = item.data(Qt.UserRole)
        self.accept()


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, worker, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.worker = worker
        self.setWindowTitle("الإعدادات")
        self.setMinimumSize(520, 700)
        self.resize(560, 880)
        self.setLayoutDirection(Qt.RightToLeft)
        self._build()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)

        lay.addWidget(h1("الإعدادات"))
        c5 = card()
        v5 = QVBoxLayout(c5)
        v5.setContentsMargins(16, 12, 16, 12)
        v5.setSpacing(6)
        t5 = QLabel("وين يروح المنشور؟")
        t5.setStyleSheet("font-weight:bold; font-size:14px;")
        v5.addWidget(t5)
        r5 = QHBoxLayout()
        r5.setSpacing(6)
        self.btn_dest_me = button("أرسلها إليّ", "primary")
        self.btn_dest_ch = button("القناة", "ghost")
        self.btn_dest_me.clicked.connect(lambda: self._set_dest(True))
        self.btn_dest_ch.clicked.connect(lambda: self._set_dest(False))
        r5.addWidget(self.btn_dest_me)
        r5.addWidget(self.btn_dest_ch)
        r5.addStretch(1)
        v5.addLayout(r5)
        self.lbl_dest_note = muted("")
        self.lbl_dest_note.setWordWrap(True)
        v5.addWidget(self.lbl_dest_note)
        lay.addWidget(c5)
        self._apply_dest()
        lay.addWidget(h2("بيانات المكتبة"))
        c1 = card()
        f1 = QFormLayout(c1)
        f1.setContentsMargins(16, 14, 16, 14)
        f1.setSpacing(10)
        self.in_handle = QLineEdit(self.settings.handle or DEFAULT_HANDLE)
        self.in_handle.setLayoutDirection(Qt.LeftToRight)
        self.in_wa = QLineEdit(self.settings.whatsapp or DEFAULT_WHATSAPP)
        self.in_wa.setLayoutDirection(Qt.LeftToRight)
        f1.addRow(muted("معرّف تليكرام"), self.in_handle)
        f1.addRow(muted("رقم واتساب"), self.in_wa)
        lay.addWidget(c1)

        lay.addWidget(h2("حسابات المصادر"))
        self.src_card = card()
        self.src_lay = QVBoxLayout(self.src_card)
        self.src_lay.setContentsMargins(14, 12, 14, 12)
        self.src_lay.setSpacing(8)
        lay.addWidget(self.src_card)

        lay.addWidget(h2("القناة"))
        c2 = card()
        l2 = QHBoxLayout(c2)
        l2.setContentsMargins(16, 12, 16, 12)
        self.lbl_target = muted(self.settings.target_label() or "ما مختارة")
        l2.addWidget(self.lbl_target, 1)
        self.btn_channel = button("تغيير القناة", "ghost")
        l2.addWidget(self.btn_channel)
        lay.addWidget(c2)

        lay.addWidget(Separator())
        lay.addWidget(h2("النشر التلقائي"))
        c3 = card()
        v3 = QVBoxLayout(c3)
        v3.setContentsMargins(16, 14, 16, 14)
        v3.setSpacing(8)
        row = QHBoxLayout()
        lbl_auto = muted("ينشر لحاله بدون ما تشوف المنشور")
        lbl_auto.setWordWrap(True)
        row.addWidget(lbl_auto, 1)
        self.sw_auto = ToggleSwitch(self.settings.auto_publish)
        row.addWidget(self.sw_auto, 0, Qt.AlignTop)
        v3.addLayout(row)
        v3.addWidget(muted(
            "مطفأ: كل منشور يجي ينتظرك بالبرنامج، تشوفه وتضغط «انشر». "
            "وإذا شغّلته: أي منشور جديد ينشر مباشرة بلا معاينة — للوجهة اللي مختارها فوق."
        ))
        lay.addWidget(c3)

        c4 = card()
        v4 = QVBoxLayout(c4)
        v4.setContentsMargins(16, 12, 16, 12)
        v4.setSpacing(8)
        r1 = QHBoxLayout()
        l1 = muted("تشغيل التطبيق مع الويندوز")
        l1.setWordWrap(True)
        r1.addWidget(l1, 1)
        self.sw_start = ToggleSwitch(self.settings.autostart)
        r1.addWidget(self.sw_start, 0, Qt.AlignTop)
        v4.addLayout(r1)
        lay.addWidget(c4)

        self._apply_dest()
        ver = muted(APP_TITLE + " " + APP_VERSION)
        ver.setAlignment(Qt.AlignCenter)
        lay.addWidget(ver)

        lay.addStretch(1)
        foot = QHBoxLayout()
        self.btn_logout = button("تسجيل الخروج", "danger")
        self.btn_cancel = button("إلغاء", "ghost")
        self.btn_save = button("حفظ", "primary")
        foot.addWidget(self.btn_logout)
        foot.addStretch(1)
        foot.addWidget(self.btn_cancel)
        foot.addWidget(self.btn_save)
        lay.addLayout(foot)

        self._rebuild_sources()
        self.btn_channel.clicked.connect(self._pick_channel)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_save.clicked.connect(self._save)
        self.btn_logout.clicked.connect(self._logout)
        inner.setMinimumHeight(lay.sizeHint().height() + 20)
        inner.setMinimumHeight(lay.sizeHint().height() + 20)

    def _apply_dest(self) -> None:
        me = self.settings.send_to_me
        self.btn_dest_me.setProperty("role", "primary" if me else "ghost")
        self.btn_dest_ch.setProperty("role", "ghost" if me else "primary")
        for b in (self.btn_dest_me, self.btn_dest_ch):
            b.style().unpolish(b)
            b.style().polish(b)
        self.lbl_dest_note.setText(
            "المنشورات تجي عندك بس (رسائلك المحفوظة) — القناة ما ينلها شي."
            if me else
            "راح ينشر بقناة: " + (self.settings.target_label() or "ما مختارة — اختارها من تحت.")
        )

    def _set_dest(self, to_me: bool) -> None:
        self.settings.send_to_me = to_me
        self._apply_dest()

    # -- المصادر ---------------------------------------------------------
    def _rebuild_sources(self) -> None:
        while self.src_lay.count():
            item = self.src_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        for src in list(self.settings.sources):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(8)
            name = QLabel("@" + src.key.lstrip("@"))
            name.setStyleSheet("font-weight:bold;")
            rl.addWidget(name, 1)
            sw = ToggleSwitch(src.enabled)
            sw.toggled.connect(lambda v, s=src: self._toggle_source(s, v))
            rl.addWidget(sw, 0)
            rm = button("حذف", "ghost")
            rm.setFixedWidth(60)
            rm.clicked.connect(lambda _=0, s=src: self._remove_source(s))
            rl.addWidget(rm, 0)
            self.src_lay.addWidget(row)
        add = QWidget()
        al = QHBoxLayout(add)
        al.setContentsMargins(0, 4, 0, 0)
        al.setSpacing(8)
        self.in_new_source = QLineEdit()
        self.in_new_source.setPlaceholderText("@username")
        self.in_new_source.setLayoutDirection(Qt.LeftToRight)
        al.addWidget(self.in_new_source, 1)
        b = button("إضافة", "primary")
        b.setFixedWidth(80)
        b.clicked.connect(self._add_source)
        al.addWidget(b, 0)
        self.src_lay.addWidget(add)

    def _toggle_source(self, src: Source, value: bool) -> None:
        src.enabled = value

    def _add_source(self) -> None:
        key = self.in_new_source.text().strip()
        if not key:
            return
        if not key.startswith("@"):
            key = "@" + key.lstrip("@")
        if any(s.key == key for s in self.settings.sources):
            self.in_new_source.clear()
            return
        self.settings.sources.append(Source(key=key))
        self.in_new_source.clear()
        self._rebuild_sources()

    def _remove_source(self, src: Source) -> None:
        if len(self.settings.sources) <= 1:
            QMessageBox.information(self, "المصادر", "لازم يبقى حساب مصدر واحد على الأقل.")
            return
        self.settings.sources = [s for s in self.settings.sources if s is not src]
        self._rebuild_sources()

    def _pick_channel(self) -> None:
        dlg = ChannelDialog(self.settings, self.worker, self)
        if dlg.exec() and dlg.chosen:
            ch = dlg.chosen
            self.settings.target_id = int(ch["id"])
            self.settings.target_title = ch["title"]
            self.settings.target_username = ch.get("username", "")
            self.lbl_target.setText(self.settings.target_label())

    def _logout(self) -> None:
        ok = QMessageBox.question(
            self, "تسجيل الخروج",
            "راح نمسح جلسة الدخول من هذا الجهاز. ترجع تسجّل دخول من جديد بالكود.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if ok == QMessageBox.Yes:
            self.worker.logout()
            self.done(2)

    def _save(self) -> None:
        if self.sw_auto.isChecked() and not self.settings.auto_publish:
            ok = QMessageBox.question(
                self, "تشغيل النشر التلقائي",
                "من هسه، كل منشور يجي من مرمزان راح ينشر بالقناة لحاله، "
                "بدون ما تشوفه وتوافق عليه.\n\nمتأكد تريد تشغّله؟",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if ok != QMessageBox.Yes:
                self.sw_auto.setChecked(False)
                return
        self.settings.handle = self.in_handle.text().strip() or DEFAULT_HANDLE
        self.settings.whatsapp = self.in_wa.text().strip() or DEFAULT_WHATSAPP
        self.settings.auto_publish = self.sw_auto.isChecked()
        self.settings.autostart = self.sw_start.isChecked()
        self.accept()
