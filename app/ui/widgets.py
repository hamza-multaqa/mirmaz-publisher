# -*- coding: utf-8 -*-
"""عناصر واجهة صغيرة."""
from __future__ import annotations

from PySide6.QtCore import (Property, QEasingCurve, QPoint, QPropertyAnimation, QRectF,
                            QSize, Qt, Signal)
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from .theme import C, fam


def h1(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setProperty("role", "h1")
    lb.setWordWrap(True)
    return lb


def h2(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setProperty("role", "h2")
    lb.setWordWrap(True)
    return lb


def muted(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setProperty("role", "muted")
    lb.setWordWrap(True)
    return lb


def num(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setProperty("role", "num")
    return lb


def button(text: str, role: str = "", parent=None) -> QPushButton:
    b = QPushButton(text, parent)
    if role:
        b.setProperty("role", role)
    b.setCursor(Qt.PointingHandCursor)
    return b


def card(parent=None, shadow: bool = True) -> QFrame:
    f = QFrame(parent)
    f.setProperty("role", "card")
    if shadow:
        _shadow(f, blur=26, dy=6, alpha=120)
    return f


def _shadow(w, blur: int = 24, dy: int = 5, alpha: int = 110) -> None:
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QGraphicsDropShadowEffect

    eff = QGraphicsDropShadowEffect(w)
    eff.setBlurRadius(blur)
    eff.setOffset(0, dy)
    eff.setColor(QColor(0, 0, 0, alpha))
    w.setGraphicsEffect(eff)


def soft(parent=None) -> QFrame:
    f = QFrame(parent)
    f.setProperty("role", "soft")
    return f


class StatusDot(QWidget):
    """نقطة حالة بلون متغير."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(10, 10)
        self._color = QColor(C["muted"])

    def set_state(self, state: str) -> None:
        self._color = QColor({"online": C["ok"], "offline": C["err"],
                              "connecting": C["warn"], "catching": C["warn"], "error": C["err"]}.get(state, C["muted"]))
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        halo = QColor(self._color)
        halo.setAlpha(60)
        p.setBrush(halo)
        p.drawEllipse(0, 0, 10, 10)
        p.setBrush(self._color)
        p.drawEllipse(2, 2, 6, 6)


class ToggleSwitch(QWidget):
    """سويتش مدوّر بسيط."""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self._checked = bool(checked)
        self._pos = 1.0 if checked else 0.0
        self.setFixedSize(48, 28)
        self.setCursor(Qt.PointingHandCursor)
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def get_knob(self) -> float:
        return self._pos

    def set_knob(self, v: float) -> None:
        self._pos = float(v)
        self.update()

    knob = Property(float, get_knob, set_knob)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, value: bool, emit: bool = False) -> None:
        value = bool(value)
        if value == self._checked:
            return
        self._checked = value
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if value else 0.0)
        self._anim.start()
        if emit:
            self.toggled.emit(value)

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.LeftButton:
            self.setChecked(not self._checked, emit=True)

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 1, 46, 26)
        track = QColor(C["brand"]) if self._checked else QColor("#8A3A4C")
        p.setPen(QPen(QColor(C["hot"] if self._checked else "#B06173"), 1))
        p.setBrush(track)
        p.drawRoundedRect(r, 13, 13)
        x = 3 + self._pos * 20
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["accent"]) if self._checked else QColor("#E4D3BC"))
        p.drawEllipse(QRectF(x, 4, 20, 20))


class Chip(QLabel):
    """وسم صغير ملوّن."""

    def __init__(self, text: str = "", tone: str = "muted", parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        col = {"ok": C["ok"], "err": C["err"], "warn": C["warn"],
               "accent": C["accent"], "muted": C["muted"]}.get(tone, C["muted"])
        bg = QColor(col)
        bg.setAlpha(28)
        self.setStyleSheet(
            "QLabel { color: %s; background: rgba(%d,%d,%d,%d); border-radius: 8px;"
            " padding: 3px 10px; font-size: 13px; font-weight: 700; font-family: '%s'; }"
            % (col, bg.red(), bg.green(), bg.blue(), bg.alpha(), fam("text"))
        )


class ElidedLabel(QLabel):
    """لابل بسطر واحد يقصّ النص بنقاط بدل ما يتقطّع."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = text or ""
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._apply()

    def setText(self, text: str) -> None:  # noqa: N802 (Qt API)
        self._full = text or ""
        self._apply()

    def fullText(self) -> str:
        return self._full

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._apply()

    def _apply(self) -> None:
        fm = self.fontMetrics()
        flat = " ".join(self._full.split())
        super().setText(fm.elidedText(flat, Qt.ElideRight, max(24, self.width() - 2)))


class Separator(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("role", "hline")
        self.setFixedHeight(1)


def brand(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setProperty("role", "brand")
    return lb


def sub(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setProperty("role", "sub")
    return lb


def nav_button(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setProperty("role", "nav")
    b.setCheckable(True)
    b.setCursor(Qt.PointingHandCursor)
    b.setLayoutDirection(Qt.RightToLeft)
    return b


def stat_card(value: str, caption: str, tone: str = "accent") -> tuple:
    """كرت رقم صغير: يرجع (الكرت، لابل الرقم)."""
    f = card(shadow=False)
    v = QVBoxLayout(f)
    v.setContentsMargins(16, 12, 16, 12)
    v.setSpacing(2)
    num = QLabel(value)
    num.setProperty("role", "statnum")
    num.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
    col = C.get(tone)
    if not col:
        col = tone if str(tone).startswith("#") else C["accent"]
    num.setStyleSheet("color:%s;" % col)
    cap = QLabel(caption)
    cap.setProperty("role", "statcap")
    cap.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
    cap.setWordWrap(True)
    v.addWidget(num)
    v.addWidget(cap)
    return f, num


def vline(parent=None) -> QFrame:
    f = QFrame(parent)
    f.setProperty("role", "hline")
    f.setFixedWidth(1)
    return f
