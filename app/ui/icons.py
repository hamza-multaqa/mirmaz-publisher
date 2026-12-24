# -*- coding: utf-8 -*-
"""أيقونات مرسومة (بدون ملفات صور)."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap


def gear_icon(color: str = "#F1E1C8", size: int = 40) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    c = size / 2.0
    outer = size * 0.40
    inner = size * 0.30
    col = QColor(color)
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    for i in range(8):
        a = math.radians(i * 45)
        x = c + math.cos(a) * (outer - size * 0.06)
        y = c + math.sin(a) * (outer - size * 0.06)
        p.drawEllipse(QPointF(x, y), size * 0.085, size * 0.085)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(col, size * 0.10))
    p.drawEllipse(QPointF(c, c), inner, inner)
    p.end()
    return QIcon(pm)


def plane_icon(color: str = "#FFFFFF", size: int = 40) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    col = QColor(color)
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    s = size
    p.drawPolygon(*[
        QPointF(s * 0.10, s * 0.50), QPointF(s * 0.92, s * 0.14),
        QPointF(s * 0.62, s * 0.88), QPointF(s * 0.50, s * 0.62),
    ])
    p.end()
    return QIcon(pm)
