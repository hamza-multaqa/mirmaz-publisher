# -*- coding: utf-8 -*-
"""نافذة المعاينة: تشوف الصورة والنص قبل النشر."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from .theme import C
from .widgets import Chip, button, card, h2, muted


class PreviewDialog(QDialog):
    """يعرض منشور جاهز: الصورة + النص النهائي + زر النشر."""

    publish_requested = Signal(dict)

    def __init__(self, data: dict, target_label: str, parent=None):
        super().__init__(parent)
        self.data = data
        self.target_label = target_label
        self._show_final = True
        self.setWindowTitle("معاينة المنشور")
        self.setMinimumSize(560, 760)
        self.resize(600, 800)
        self.setLayoutDirection(Qt.RightToLeft)
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

        top = QHBoxLayout()
        top.addWidget(h2("هذا اللي راح ينشر"))
        top.addStretch(1)
        self.chip = Chip("معاينة", "accent")
        top.addWidget(self.chip)
        root.addLayout(top)

        root.addWidget(muted("القناة: " + (self.target_label or "—")))

        self.img = QLabel()
        self.img.setAlignment(Qt.AlignCenter)
        self.img.setMinimumHeight(240)
        self.img.setMaximumHeight(300)
        self.img.setStyleSheet(
            "QLabel { background:%s; border:1px solid %s; border-radius:12px; }"
            % (C["inset"], C["edge"])
        )
        path = self.data.get("media_path")
        if path:
            pm = QPixmap(path)
            if not pm.isNull():
                self.img.setPixmap(pm.scaled(520, 290, Qt.KeepAspectRatio,
                                             Qt.SmoothTransformation))
            else:
                self.img.setText("الصورة مو محمّلة")
        else:
            self.img.setText("هذي الرسالة بلا صورة")
        root.addWidget(self.img)

        bar = QHBoxLayout()
        self.btn_final = button("النص النهائي", "ghost")
        self.btn_orig = button("النص الأصلي", "ghost")
        bar.addWidget(self.btn_final)
        bar.addWidget(self.btn_orig)
        bar.addStretch(1)
        root.addLayout(bar)

        self.txt = QPlainTextEdit()
        self.txt.setReadOnly(True)
        self.txt.setLayoutDirection(Qt.RightToLeft)
        self.txt.setPlainText(self.data.get("text_final", ""))
        self.txt.setMinimumHeight(240)
        root.addWidget(self.txt, 1)

        self.note = muted("")
        root.addWidget(self.note)

        foot = QHBoxLayout()
        self.btn_close = button("سكّر", "ghost")
        self.btn_pub = button("انشر بالقناة", "primary")
        foot.addWidget(self.btn_close)
        foot.addStretch(1)
        foot.addWidget(self.btn_pub)
        root.addLayout(foot)

        self.btn_final.clicked.connect(lambda: self._show(True))
        self.btn_orig.clicked.connect(lambda: self._show(False))
        self.btn_close.clicked.connect(self.reject)
        self.btn_pub.clicked.connect(self._publish)

    def _show(self, final: bool) -> None:
        self._show_final = final
        self.txt.setPlainText(
            self.data.get("text_final", "") if final else self.data.get("text_original", "")
        )

    def _publish(self) -> None:
        self.btn_pub.setEnabled(False)
        self.btn_pub.setText("جاري النشر…")
        self.note.setText("ناطر رد تليكرام…")
        self.publish_requested.emit(self.data)

    def on_result(self, result: dict) -> None:
        if result.get("status") == "sent":
            self.chip.setText("اننشر")
            self.chip.set_tone("ok")
            self.note.setText("تم النشر بالقناة.")
            self.btn_pub.setText("اننشر ✓")
            self.btn_close.setText("سكّر")
            self.btn_close.setFocus()
        else:
            self.chip.setText("فشل")
            self.chip.set_tone("err")
            self.note.setText(result.get("error") or "صار خطأ.")
            self.btn_pub.setEnabled(True)
            self.btn_pub.setText("جرّب مرة ثانية")
