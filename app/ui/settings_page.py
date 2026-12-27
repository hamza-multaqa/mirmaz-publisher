# -*- coding: utf-8 -*-
"""صفحة الإعدادات: التوكن، القناة، بيانات المكتبة، المصادر."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QScrollArea, QVBoxLayout, QWidget)

from ..config import DEFAULT_HANDLE, DEFAULT_SOURCE, DEFAULT_WHATSAPP, Settings, Source
from ..paths import APP_TITLE, APP_VERSION
from .theme import C
from .widgets import Separator, ToggleSwitch, button, card, h1, h2, muted


class SettingsPage(QWidget):
    def __init__(self, settings: Settings, worker, on_saved, on_check, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.worker = worker
        self.on_saved = on_saved
        self.on_check = on_check
        self.setLayoutDirection(Qt.RightToLeft)
        self._build()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        root = QVBoxLayout(inner)
        root.setContentsMargins(0, 2, 10, 8)
        root.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(h1("الإعدادات"))
        head.addStretch(1)
        self.btn_check = button("فحص الإعداد", "primary")
        self.btn_check.clicked.connect(lambda: self.on_check())
        head.addWidget(self.btn_check)
        root.addLayout(head)

        # -- البوت
        c1 = card(shadow=False)
        v1 = QVBoxLayout(c1)
        v1.setContentsMargins(16, 14, 16, 14)
        v1.setSpacing(8)
        v1.addWidget(h2("بوت تليكرام"))
        v1.addWidget(muted(
            "التوكن من @BotFather (/mybots ← بوتك ← API Token). "
            "يبقى على هذا الجهاز فقط، وما ينكتب بأي رسالة أو سجل."
        ))
        row = QHBoxLayout()
        self.in_token = QLineEdit(self.settings.bot_token)
        self.in_token.setEchoMode(QLineEdit.Password)
        self.in_token.setPlaceholderText("123456789:AAE…")
        self.in_token.setLayoutDirection(Qt.LeftToRight)
        row.addWidget(self.in_token, 1)
        b_show = button("إظهار", "ghost")
        b_show.setCheckable(True)
        b_show.toggled.connect(
            lambda v: self.in_token.setEchoMode(QLineEdit.Normal if v else QLineEdit.Password)
        )
        row.addWidget(b_show, 0)
        v1.addLayout(row)
        self.lbl_bot = muted("")
        v1.addWidget(self.lbl_bot)
        root.addWidget(c1)

        # -- القناة
        c2 = card(shadow=False)
        v2 = QVBoxLayout(c2)
        v2.setContentsMargins(16, 14, 16, 14)
        v2.setSpacing(8)
        v2.addWidget(h2("قناة النشر"))
        v2.addWidget(muted(
            "معرّف القناة أو @اسمها. البوت لازم يكون أدمن بيها وصلاحية «نشر المنشورات»."
        ))
        row2 = QHBoxLayout()
        self.in_channel = QLineEdit(self.settings.target_channel)
        self.in_channel.setPlaceholderText("@m_almultaqa")
        self.in_channel.setLayoutDirection(Qt.LeftToRight)
        row2.addWidget(self.in_channel, 1)
        v2.addLayout(row2)
        self.lbl_channel = muted("")
        v2.addWidget(self.lbl_channel)
        root.addWidget(c2)

        # -- بيانات المكتبة
        c3 = card(shadow=False)
        v3 = QVBoxLayout(c3)
        v3.setContentsMargins(16, 14, 16, 14)
        v3.setSpacing(8)
        v3.addWidget(h2("بيانات المكتبة"))
        v3.addWidget(muted("تنكتب بالنص بدل الفراغات اللي يخليها مرمزان."))
        f3 = QFormLayout()
        f3.setSpacing(8)
        self.in_handle = QLineEdit(self.settings.handle or DEFAULT_HANDLE)
        self.in_handle.setLayoutDirection(Qt.LeftToRight)
        self.in_wa = QLineEdit(self.settings.whatsapp or DEFAULT_WHATSAPP)
        self.in_wa.setLayoutDirection(Qt.LeftToRight)
        f3.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        f3.addRow(muted("معرّف تليكرام"), self.in_handle)
        f3.addRow(muted("رقم واتساب"), self.in_wa)
        v3.addLayout(f3)
        root.addWidget(c3)

        # -- المصادر
        c4 = card(shadow=False)
        self.src_lay = QVBoxLayout(c4)
        self.src_lay.setContentsMargins(16, 14, 16, 14)
        self.src_lay.setSpacing(8)
        self.src_lay.addWidget(h2("حسابات المصادر"))
        self.src_lay.addWidget(muted("المحادثات اللي ينتبه لها البوت. الافتراضي حساب مرمزان التجاري."))
        self._rebuild_sources()
        root.addWidget(c4)

        # -- خيارات
        c5 = card(shadow=False)
        v5 = QVBoxLayout(c5)
        v5.setContentsMargins(16, 14, 16, 14)
        v5.setSpacing(10)
        r1 = QHBoxLayout()
        t1 = muted("النشر التلقائي — ينشر لحاله بلا ما تشوف المنشور")
        t1.setWordWrap(True)
        r1.addWidget(t1, 1)
        self.sw_auto = ToggleSwitch(self.settings.auto_publish)
        r1.addWidget(self.sw_auto, 0, Qt.AlignTop)
        v5.addLayout(r1)
        r2 = QHBoxLayout()
        t2 = muted("تشغيل التطبيق مع الويندوز")
        t2.setWordWrap(True)
        r2.addWidget(t2, 1)
        self.sw_start = ToggleSwitch(self.settings.autostart)
        r2.addWidget(self.sw_start, 0, Qt.AlignTop)
        v5.addLayout(r2)
        root.addWidget(c5)

        root.addWidget(Separator())
        foot = QHBoxLayout()
        ver = muted(APP_TITLE + " " + APP_VERSION)
        foot.addWidget(ver)
        foot.addStretch(1)
        self.btn_save = button("حفظ الإعدادات", "primary")
        self.btn_save.clicked.connect(self._save)
        foot.addWidget(self.btn_save)
        root.addLayout(foot)
        root.addStretch(1)

    # ------------------------------------------------------------------
    def _rebuild_sources(self) -> None:
        while self.src_lay.count() > 2:
            item = self.src_lay.takeAt(2)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        for src in list(self.settings.sources):
            row = QWidget()
            row.setProperty("role", "row")
            row.setStyleSheet("background: transparent;")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(8)
            name = QLabel("@" + src.key.lstrip("@"))
            name.setStyleSheet("font-weight:bold; background: transparent;")
            name.setAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
            rl.addWidget(name, 1)
            sw = ToggleSwitch(src.enabled)
            sw.toggled.connect(lambda v, s=src: setattr(s, "enabled", v))
            rl.addWidget(sw, 0)
            rm = button("حذف", "ghost")
            rm.setFixedWidth(62)
            rm.clicked.connect(lambda _=0, s=src: self._remove_source(s))
            rl.addWidget(rm, 0)
            self.src_lay.addWidget(row)
        add = QWidget()
        add.setProperty("role", "row")
        add.setStyleSheet("background: transparent;")
        al = QHBoxLayout(add)
        al.setContentsMargins(0, 4, 0, 0)
        al.setSpacing(8)
        self.in_new_source = QLineEdit()
        self.in_new_source.setPlaceholderText("@Mirmaz_Commercial")
        self.in_new_source.setLayoutDirection(Qt.LeftToRight)
        al.addWidget(self.in_new_source, 1)
        b = button("إضافة", "primary")
        b.setFixedWidth(80)
        b.clicked.connect(self._add_source)
        al.addWidget(b, 0)
        self.src_lay.addWidget(add)

    def _add_source(self) -> None:
        key = self.in_new_source.text().strip()
        if not key:
            return
        if not key.startswith("@") and not key.lstrip("-").isdigit():
            key = "@" + key.lstrip("@")
        if any(s.key.lower() == key.lower() for s in self.settings.sources):
            self.in_new_source.clear()
            return
        self.settings.sources.append(Source(key=key))
        self.in_new_source.clear()
        self._rebuild_sources()

    def _remove_source(self, src: Source) -> None:
        if len(self.settings.sources) <= 1:
            return
        self.settings.sources = [s for s in self.settings.sources if s is not src]
        self._rebuild_sources()

    # ------------------------------------------------------------------
    def set_check(self, result: dict) -> None:
        token = result.get("token") or {}
        conn = result.get("connection") or {}
        chan = result.get("channel") or {}
        self.lbl_bot.setText((token.get("text") or "—") + "  ·  " + (conn.get("text") or "—"))
        self.lbl_channel.setText(chan.get("text") or "—")
        for lbl, item in ((self.lbl_bot, token), (self.lbl_channel, chan)):
            ok = bool(item.get("ok"))
            lbl.setStyleSheet("color:%s;" % (C["ok"] if ok else C["warn"]))

    def _save(self) -> None:
        s = self.settings
        s.bot_token = self.in_token.text().strip()
        s.target_channel = self.in_channel.text().strip()
        s.handle = self.in_handle.text().strip() or DEFAULT_HANDLE
        s.whatsapp = self.in_wa.text().strip() or DEFAULT_WHATSAPP
        s.auto_publish = self.sw_auto.isChecked()
        s.autostart = self.sw_start.isChecked()
        if not s.sources:
            s.sources = [Source(key=DEFAULT_SOURCE)]
        s.save()
        self.on_saved()
