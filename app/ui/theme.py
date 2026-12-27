# -*- coding: utf-8 -*-
"""هوية مكتبة الملتقى: نفس ألوان وخطوط تطبيق الكتب (RTL، داكن)."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from ..paths import fonts_dir

# نفس عائلة ألوان تطبيق الكتب
BRAND = "#850A36"        # العنابي الأساسي
BRAND_DEEP = "#4A0620"   # العنابي الغامق
HOT = "#A81545"          # العنابي الحار (hover)
GOLD = "#F3C15E"         # الذهبي

C = {
    "bg": "#180209",
    "rail": "#20040C",
    "panel": "#45121B",
    "inset": "#380D14",
    "edge": "#5A2330",
    "text": "#F1E1C8",
    "muted": "#C6A99C",
    "accent": GOLD,
    "brand": BRAND,
    "brand_deep": BRAND_DEEP,
    "hot": HOT,
    "hover": "#521A25",
    "soft": "#3D1019",
    "ok": "#4FBF8B",
    "err": "#E5645A",
    "warn": GOLD,
}

_FAMILIES: dict = {}


def load_fonts() -> None:
    d = fonts_dir()
    if d.is_dir():
        for f in sorted(d.glob("*.ttf")) + sorted(d.glob("*.otf")):
            QFontDatabase.addApplicationFont(str(f))
    fams = set(QFontDatabase.families())
    _FAMILIES["head"] = next((f for f in ("PNU", "Tajawal", "Cairo") if f in fams), "Tajawal")
    _FAMILIES["text"] = next((f for f in ("Tajawal Medium", "Tajawal", "Cairo") if f in fams), "Tajawal")
    _FAMILIES["num"] = "Cairo" if "Cairo" in fams else _FAMILIES["text"]


def fam(role: str = "text") -> str:
    if not _FAMILIES:
        load_fonts()
    return _FAMILIES.get(role, _FAMILIES.get("text", "Tajawal"))


def font(role: str = "text", size: int = 13, bold: bool = False) -> QFont:
    f = QFont(fam(role))
    f.setPixelSize(size)
    f.setBold(bold)
    return f


def color(name: str) -> QColor:
    return QColor(C.get(name, "#ffffff"))


def apply_theme(app: QApplication) -> None:
    load_fonts()
    app.setFont(font("text", 13))
    app.setStyleSheet(qss())


_QSS_TEMPLATE = """
* {
    font-family: "%(ftext)s", "%(fhead)s";
    font-size: 13px;
    color: %(text)s;
}
QWidget { background: %(bg)s; }
QDialog, QMainWindow { background: %(bg)s; }
QLabel { background: transparent; }
QWidget[role="row"] { background: transparent; }

QLabel[role="h1"] { font-family: "%(fhead)s"; font-size: 19px; font-weight: bold; color: %(text)s; }
QLabel[role="h2"] { font-family: "%(fhead)s"; font-size: 15px; font-weight: bold; color: %(text)s; }
QLabel[role="muted"] { color: %(muted)s; font-size: 12px; }
QLabel[role="num"] { font-family: "%(fnum)s"; font-size: 12px; }
QLabel[role="accent"] { color: %(accent)s; font-weight: bold; }

QFrame[role="card"] {
    background: %(panel)s;
    border: 1px solid %(edge)s;
    border-radius: 14px;
}
QFrame[role="soft"] {
    background: %(inset)s;
    border: 1px solid %(edge)s;
    border-radius: 12px;
}
QFrame[role="hline"] { background: %(edge)s; max-height: 1px; border: none; }

QPushButton {
    background: %(soft)s;
    border: 1px solid %(edge)s;
    border-radius: 10px;
    padding: 9px 14px;
    font-weight: bold;
}
QPushButton:hover { background: %(hover)s; }
QPushButton:pressed { background: %(inset)s; }
QPushButton:disabled { color: #8A6A63; border-color: #46202A; background: %(soft)s; }

QPushButton[role="primary"] {
    background: %(brand)s;
    border: 1px solid %(brand)s;
    color: #FFFFFF;
    font-weight: bold;
}
QPushButton[role="primary"]:hover { background: %(hot)s; border-color: %(hot)s; }
QPushButton[role="primary"]:disabled { background: #3A0C1B; border-color: #4A0620; color: #9B7C86; }

QPushButton[role="ghost"] {
    background: transparent;
    border: 1px solid %(edge)s;
    color: %(muted)s;
    font-weight: normal;
}
QPushButton[role="ghost"]:hover { background: %(hover)s; color: %(text)s; }

QPushButton[role="danger"] { color: %(err)s; border-color: #5A2620; background: #2A0F0C; }

QLineEdit, QComboBox, QSpinBox { font-family: "Segoe UI"; font-size: 14px; min-height: 22px; }
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox {
    background: %(inset)s;
    border: 1px solid %(edge)s;
    border-radius: 10px;
    padding: 8px 12px;
    selection-background-color: %(brand)s;
    selection-color: #FFFFFF;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid %(brand)s;
}
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView {
    background: %(panel)s;
    border: 1px solid %(edge)s;
    selection-background-color: %(brand)s;
    outline: none;
    padding: 4px;
}

QTabWidget::pane { border: none; background: transparent; }
QTabBar { background: transparent; }
QTabBar::tab {
    background: transparent;
    color: %(muted)s;
    padding: 8px 14px;
    margin-left: 4px;
    border: none;
    border-radius: 10px;
    font-weight: bold;
}
QTabBar::tab:selected { background: %(brand)s; color: #FFFFFF; }
QTabBar::tab:hover { color: %(text)s; }

QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: %(edge)s; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: %(hot)s; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }


/* ---------- الشريط الجانبي واللوحة ---------- */
QFrame[role="rail"] {
    background: %(rail)s;
    border: 1px solid %(edge)s;
    border-radius: 16px;
}
QLabel[role="brand"] { font-family: "%(fhead)s"; font-size: 18px; font-weight: bold; color: %(text)s; }
QLabel[role="sub"] { color: %(muted)s; font-size: 10px; letter-spacing: 2px; }
QLabel[role="statnum"] { font-family: "%(fnum)s"; font-size: 22px; font-weight: bold; color: %(accent)s; }
QLabel[role="statcap"] { color: %(muted)s; font-size: 11px; }

QPushButton[role="nav"] {
    background: transparent;
    border: none;
    border-radius: 10px;
    padding: 11px 14px;
    text-align: right;
    color: %(muted)s;
    font-family: "%(fhead)s";
    font-size: 14px;
    font-weight: bold;
}
QPushButton[role="nav"]:hover { background: %(hover)s; color: %(text)s; }
QPushButton[role="nav"]:checked { background: %(brand)s; color: #FFFFFF; }

QListWidget[role="inbox"] {
    background: %(inset)s;
    border: 1px solid %(edge)s;
    border-radius: 12px;
    padding: 6px;
    outline: none;
}
QListWidget[role="inbox"]::item {
    padding: 10px 12px;
    border-radius: 9px;
    margin: 2px 0px;
}
QListWidget[role="inbox"]::item:hover { background: %(hover)s; }
QListWidget[role="inbox"]::item:selected { background: %(brand)s; color: #FFFFFF; }

QSplitter::handle { background: transparent; }
QSplitter::handle:horizontal { width: 10px; }

QToolTip {
    background: %(panel)s;
    color: %(text)s;
    border: 1px solid %(edge)s;
    padding: 6px 8px;
    border-radius: 8px;
}

QMenu { background: %(panel)s; border: 1px solid %(edge)s; padding: 6px; }
QMenu::item { padding: 8px 18px; border-radius: 8px; }
QMenu::item:selected { background: %(brand)s; color: #FFFFFF; }

QMessageBox { background: %(bg)s; }
QMessageBox QLabel { color: %(text)s; }
"""


def qss() -> str:
    return _QSS_TEMPLATE % {
        "bg": C["bg"], "panel": C["panel"], "inset": C["inset"],
        "edge": C["edge"], "text": C["text"], "muted": C["muted"],
        "accent": C["accent"], "brand": C["brand"], "brand_deep": C["brand_deep"],
        "hot": C["hot"], "hover": C["hover"], "soft": C["soft"], "err": C["err"],
        "fhead": fam("head"), "ftext": fam("text"), "fnum": fam("num"),
        "rail": C["rail"],
    }
