# -*- coding: utf-8 -*-
"""شاشة الفحص: توكن البوت، الربط بالحساب، وصلاحية النشر بالقناة."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget)

from ..config import Settings
from ..paths import APP_TITLE
from .theme import C
from .widgets import Chip, button, card, h1, h2, muted

ROWS = (
    ("token", "١. توكن البوت",
     "من @BotFather: /mybots ← بوتك ← API Token. الصقه هنا (يبقى على جهازك)."),
    ("connection", "٢. الربط بحسابك",
     "تليكرام ← الإعدادات ← الملف الشخصي ← «أتمتة المحادثات» ← اختار البوت، "
     "وحدّد محادثة مرمزان بس، وسمح له يقرأ الرسائل."),
    ("channel", "٣. النشر بالقناة",
     "ضيف البوت أدمن بقناة مكتبة الملتقى، وفعّل صلاحية «نشر المنشورات»."),
)


class ChecklistDialog(QDialog):
    def __init__(self, settings: Settings, worker, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.worker = worker
        self._rows = {}
        self.setWindowTitle(APP_TITLE + " — فحص الإعداد")
        self.setMinimumSize(560, 600)
        self.resize(600, 640)
        self.setLayoutDirection(Qt.RightToLeft)
        self._build()
        worker.sig_check.connect(self._on_check)
        self.finished.connect(self._cleanup)
        self._run()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 16)
        root.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(h1("شنو ناقص؟"))
        head.addStretch(1)
        self.chip = Chip("جاري الفحص…", "accent")
        head.addWidget(self.chip, 0, Qt.AlignTop)
        root.addLayout(head)
        root.addWidget(muted(
            "البرنامج يشتغل من تليكرام نفسه — بلا api_id وبلا my.telegram.org. "
            "الفحص يقولك أي خطوة ناقصة بالضبط."
        ))

        for key, title, hint in ROWS:
            c = card(shadow=False)
            lay = QVBoxLayout(c)
            lay.setContentsMargins(16, 12, 16, 12)
            lay.setSpacing(6)
            top = QHBoxLayout()
            top.addWidget(h2(title))
            top.addStretch(1)
            chip = Chip("—", "muted")
            top.addWidget(chip, 0, Qt.AlignTop)
            lay.addLayout(top)
            text = QLabel("—")
            text.setWordWrap(True)
            lay.addWidget(text)
            if key == "token":
                row = QHBoxLayout()
                self.in_token = QLineEdit(self.settings.bot_token)
                self.in_token.setEchoMode(QLineEdit.Password)
                self.in_token.setPlaceholderText("123456789:AAE…")
                self.in_token.setLayoutDirection(Qt.LeftToRight)
                row.addWidget(self.in_token, 1)
                b = button("احفظ وافحص", "primary")
                b.clicked.connect(self._save_token)
                row.addWidget(b, 0)
                lay.addLayout(row)
            lay.addWidget(muted(hint))
            self._rows[key] = (chip, text)
            root.addWidget(c)

        root.addStretch(1)
        foot = QHBoxLayout()
        self.btn_again = button("افحص مرة ثانية", "ghost")
        self.btn_done = button("تم", "primary")
        foot.addWidget(self.btn_again)
        foot.addStretch(1)
        foot.addWidget(self.btn_done)
        root.addLayout(foot)
        self.btn_again.clicked.connect(self._run)
        self.btn_done.clicked.connect(self.accept)

    def _cleanup(self, *_a) -> None:
        try:
            self.worker.sig_check.disconnect(self._on_check)
        except Exception:
            pass

    # ------------------------------------------------------------------
    def _run(self) -> None:
        self.chip.setText("جاري الفحص…")
        self.chip.set_tone("accent")
        self.btn_again.setEnabled(False)
        self.worker.check()

    def _save_token(self) -> None:
        token = self.in_token.text().strip()
        if not token:
            self._set("token", "err", "اكتب التوكن أول.")
            return
        self.settings.bot_token = token
        self.settings.save()
        self.worker.refresh()
        self._run()

    def _set(self, key: str, tone: str, text: str) -> None:
        chip, lbl = self._rows[key]
        label = {"ok": "جاهز", "err": "مشكلة", "off": "موقّف",
                 "missing": "ناقص", "accent": "…"}.get(tone, "—")
        chip.setText(label)
        chip.set_tone(tone)
        lbl.setText(text)
        color = {"ok": C["ok"], "err": C["err"], "off": C["warn"]}.get(tone)
        lbl.setStyleSheet("color:%s;" % color if color else "")

    def _on_check(self, result: dict) -> None:
        self.btn_again.setEnabled(True)
        ok = 0
        for key in ("token", "connection", "channel"):
            item = result.get(key) or {}
            tone = item.get("state") or ("ok" if item.get("ok") else "missing")
            self._set(key, tone, item.get("text") or "—")
            if item.get("ok"):
                ok += 1
        if ok == 3:
            self.chip.setText("كله جاهز ✓")
            self.chip.set_tone("ok")
        elif ok == 0:
            self.chip.setText("ابدأ بالتوكن")
            self.chip.set_tone("err")
        else:
            self.chip.setText("%d من ٣ جاهز" % ok)
            self.chip.set_tone("warn")
