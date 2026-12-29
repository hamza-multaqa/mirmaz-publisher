# -*- coding: utf-8 -*-
"""هوية مكتبة الملتقى: نفس ألوان وخطوط تطبيق الكتب (RTL، داكن)."""
from __future__ import annotations

from PySide6.QtGui import QBrush, QColor, QFont, QFontDatabase, QPainter, QPalette, QRadialGradient
from PySide6.QtWidgets import QApplication

from ..paths import fonts_dir

# لوحة النماذج المعتمدة: أساس دافي غامق، العنابي للتأكيد بس، ذهبي للتحذير
BRAND = "#801435"        # العنابي الأساسي
BRAND_DEEP = "#4A0620"   # العنابي الغامق
HOT = "#A91E48"          # العنابي الحار (hover)
GOLD = "#D9B478"         # الذهبي

C = {
    "bg": "#100E0E",
    "bg_glow": "#2A1219",
    "rail": "#131011",
    "panel": "#1B1718",
    "panel_top": "#1E1A1B",
    "inset": "#151213",
    "edge": "#2B2426",
    "edge_soft": "#221D1F",
    "text": "#F4EDEF",
    "muted": "#C9BCC0",
    "accent": GOLD,
    "brand": BRAND,
    "brand_deep": BRAND_DEEP,
    "hot": HOT,
    "hover": "#251F21",
    "soft": "#191516",
    "ok": "#4EA87A",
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


def font(role: str = "text", size: int = 15, bold: bool = False) -> QFont:
    f = QFont(fam(role))
    f.setPixelSize(size)
    f.setBold(bold)
    return f


def color(name: str) -> QColor:
    return QColor(C.get(name, "#ffffff"))


def apply_theme(app: QApplication) -> None:
    load_fonts()
    app.setFont(font("text", 15))
    pal = app.palette()
    pal.setColor(QPalette.Window, QColor(C["bg"]))
    pal.setColor(QPalette.WindowText, QColor(C["text"]))
    pal.setColor(QPalette.Base, QColor(C["inset"]))
    pal.setColor(QPalette.AlternateBase, QColor(C["panel"]))
    pal.setColor(QPalette.Text, QColor(C["text"]))
    pal.setColor(QPalette.Button, QColor(C["soft"]))
    pal.setColor(QPalette.ButtonText, QColor(C["text"]))
    pal.setColor(QPalette.Highlight, QColor(C["brand"]))
    pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ToolTipBase, QColor(C["panel"]))
    pal.setColor(QPalette.ToolTipText, QColor(C["text"]))
    app.setPalette(pal)
    app.setStyleSheet(qss())


def paint_glow(widget) -> None:
    """خلفية النافذة: أساس دافي غامق بيه وهج عنابي خفيف بأعلى اليمين."""
    p = QPainter(widget)
    p.setRenderHint(QPainter.Antialiasing)
    r = widget.rect()
    if r.isEmpty():
        return
    g = QRadialGradient(r.width() * 0.16, -r.height() * 0.04,
                        max(r.width(), r.height()) * 1.05)
    g.setColorAt(0.0, QColor(C["bg_glow"]))
    g.setColorAt(0.40, QColor("#170F11"))
    g.setColorAt(1.0, QColor("#0C0A0A"))
    p.fillRect(r, QBrush(g))


_QSS_TEMPLATE = """
* {
    font-family: "%(ftext)s", "%(fhead)s";
    font-size: 15px;
    color: %(text)s;
}
QWidget { background: transparent; }
QDialog { background: %(bg)s; }
QMainWindow { background: %(bg)s; }
QLabel { background: transparent; }
QWidget[role="row"] { background: transparent; }

QLabel[role="h1"] { font-family: "%(fhead)s"; font-size: 22px; font-weight: bold; color: %(text)s; }
QLabel[role="h2"] { font-family: "%(fhead)s"; font-size: 17px; font-weight: bold; color: %(text)s; }
QLabel[role="muted"] { color: %(muted)s; font-size: 14px; }
QLabel[role="num"] { font-family: "%(fnum)s"; font-size: 14px; }
QLabel[role="accent"] { color: %(accent)s; font-weight: bold; }

QFrame[role="card"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 %(panel_top)s, stop:1 %(panel)s);
    border: 1px solid %(edge)s;
    border-radius: 16px;
}
QFrame[role="soft"] {
    background: %(soft)s;
    border: 1px solid %(edge_soft)s;
    border-radius: 14px;
}
QFrame[role="hline"] { background: %(edge)s; max-height: 1px; border: none; }

QPushButton {
    background: %(soft)s;
    border: 1px solid %(edge)s;
    border-radius: 12px;
    padding: 10px 16px;
    font-weight: bold;
}
QPushButton:hover { background: %(hover)s; }
QPushButton:pressed { background: %(inset)s; }
QPushButton:disabled { color: #7C6A6C; border-color: #2A2325; background: %(soft)s; }

QPushButton[role="primary"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 %(hot)s, stop:1 %(brand)s);
    border: 1px solid %(hot)s;
    color: #FFFFFF;
    font-weight: bold;
}
QPushButton[role="primary"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #B8244F, stop:1 %(hot)s);
    border-color: #B8244F;
}
QPushButton[role="primary"]:disabled { background: #3A1220; border-color: #4A0620; color: #A98D96; }

QPushButton[role="ghost"] {
    background: transparent;
    border: 1px solid %(edge)s;
    color: %(muted)s;
    font-weight: normal;
}
QPushButton[role="ghost"]:hover { background: %(hover)s; color: %(text)s; }

QPushButton[role="danger"] { color: %(err)s; border-color: #5A2A26; background: #24100E; }

QLineEdit, QComboBox, QSpinBox { font-family: "Segoe UI"; font-size: 16px; min-height: 24px; }
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox {
    background: %(inset)s;
    border: 1px solid %(edge)s;
    border-radius: 12px;
    padding: 9px 13px;
    selection-background-color: %(brand)s;
    selection-color: #FFFFFF;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid %(brand)s;
}
QComboBox::drop-down { border: none; width: 26px; }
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
    padding: 9px 16px;
    margin-left: 4px;
    border: none;
    border-radius: 12px;
    font-weight: bold;
}
QTabBar::tab:selected { background: %(brand)s; color: #FFFFFF; }
QTabBar::tab:hover { color: %(text)s; }

QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 11px; margin: 2px; }
QScrollBar::handle:vertical { background: %(edge)s; border-radius: 5px; min-height: 34px; }
QScrollBar::handle:vertical:hover { background: %(hot)s; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }


/* ---------- الشريط الجانبي واللوحة ---------- */
QFrame[role="rail"] {
    background: %(rail)s;
    border: 1px solid %(edge_soft)s;
    border-radius: 18px;
}
QLabel[role="brand"] { font-family: "%(fhead)s"; font-size: 21px; font-weight: bold; color: %(text)s; }
QLabel[role="sub"] { color: %(muted)s; font-size: 11px; letter-spacing: 2px; }
QLabel[role="statnum"] { font-family: "%(fnum)s"; font-size: 27px; font-weight: bold; color: %(accent)s; }
QLabel[role="statcap"] { color: %(muted)s; font-size: 13px; }

QPushButton[role="nav"] {
    background: transparent;
    border: none;
    border-radius: 12px;
    padding: 12px 16px;
    text-align: right;
    color: %(muted)s;
    font-family: "%(fhead)s";
    font-size: 16px;
    font-weight: bold;
}
QPushButton[role="nav"]:hover { background: %(hover)s; color: %(text)s; }
QPushButton[role="nav"]:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 %(hot)s, stop:1 %(brand)s);
    color: #FFFFFF;
}

QListWidget[role="inbox"] {
    background: %(inset)s;
    border: 1px solid %(edge_soft)s;
    border-radius: 14px;
    padding: 6px;
    outline: none;
}
QListWidget[role="inbox"]::item {
    padding: 11px 13px;
    border-radius: 10px;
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
    padding: 7px 10px;
    border-radius: 9px;
}

QMenu { background: %(panel)s; border: 1px solid %(edge)s; padding: 6px; }
QMenu::item { padding: 9px 18px; border-radius: 9px; }
QMenu::item:selected { background: %(brand)s; color: #FFFFFF; }

QMessageBox { background: %(bg)s; }
QMessageBox QLabel { color: %(text)s; }
"""


def qss() -> str:
    return _QSS_TEMPLATE % {
        "bg": C["bg"], "glow": C["bg_glow"], "panel": C["panel"], "panel_top": C["panel_top"],
        "inset": C["inset"], "edge": C["edge"], "edge_soft": C["edge_soft"],
        "text": C["text"], "muted": C["muted"],
        "accent": C["accent"], "brand": C["brand"], "brand_deep": C["brand_deep"],
        "hot": C["hot"], "hover": C["hover"], "soft": C["soft"], "err": C["err"],
        "fhead": fam("head"), "ftext": fam("text"), "fnum": fam("num"),
        "rail": C["rail"],
    }
