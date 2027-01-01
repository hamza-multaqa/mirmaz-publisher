# -*- coding: utf-8 -*-
"""التشغيل مع الويندوز — تلقائي دايماً، ويصلّح نفسه بكل تشغيل.

الطريقة: قيمة باسم MultaqaPublisher بمفتاح HKCU\\...\\Run (بلا صلاحيات أدمن،
وبلا نافذة أوامر لأن الـexe مبني بلا كونسول). الأمر اللي ينكتب:

    "C:\\...\\MultaqaPublisher.exe" --boot

ليش كان يتوقف:
- البرنامج يسجّل مسار الـexe. بعد التحديث الذاتي يشتغل من مجلد versions المؤقت،
  وإذا انحفظ ذاك المسار بالريجستري ينمسح مع تنظيف النسخ القديمة — فيبقى مفتاح
  ويندوز يشير لملف ماكو، وويندوز يسكته بلا أي رسالة.
- كان بي خيار بالإعدادات؛ إذا رجع False (ملف إعدادات قديم أو مسترجع) كل تشغيل
  يمسح المفتاح.

هسه: المسار الثابت بس ينكتب (ما نكتب مسار مجلد versions أبداً)، والمفتاح ينكتب
من جديد بكل تشغيل إذا اختلف، وبعد كل تحديث، وإذا الملف انتقل لمكان ثاني.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

from .paths import app_data_dir

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "MultaqaPublisher"
BOOT_FLAG = "--boot"        # يعني: افتح بالخلفية بلا نافذة
SHORTCUT_NAME = "MultaqaPublisher.lnk"

# آخر نتيجة بالعربي — تنكتب بالسجل وتنعرض بالإعدادات.
LAST_STATUS = ""


# --------------------------------------------------------------- المسار
def command_for(exe: str) -> str:
    """الأمر اللي ينكتب بالريجستري: مسار بين علامات تنصيص + علامة الإقلاع."""
    return '"%s" %s' % (exe, BOOT_FLAG)


def exe_in_command(value: str) -> str:
    """يطلّع مسار الـexe من أمر محفوظ ("" إذا ما عرف)."""
    text = (value or "").strip()
    if not text:
        return ""
    if text.startswith('"'):
        end = text.find('"', 1)
        return text[1:end] if end > 1 else ""
    return text.split(" ")[0]


def in_versions_dir(exe) -> bool:
    """الـexe جاي من مجلد نسخ التحديث (يعني مسار مؤقت ينمسح)؟"""
    if not exe:
        return False
    try:
        path = Path(str(exe)).resolve()
        root = (app_data_dir() / "versions").resolve()
        return root in path.parents
    except Exception:
        return False


def target_exe(settings=None, current: Optional[str] = None) -> str:
    """الـexe الثابت اللي لازم يفتح مع الويندوز.

    ما نرجع مسار مجلد versions أبداً: ذاك ينمسح بعد تحديثين، والمفتاح يبقى ميت.
    """
    stored = str(getattr(settings, "install_path", "") or "").strip()
    if stored and Path(stored).is_file() and not in_versions_dir(stored):
        return stored
    exe = str(current or sys.executable or "")
    if exe and Path(exe).is_file() and not in_versions_dir(exe):
        return exe
    return ""


def remember_install(settings, current: Optional[str] = None) -> str:
    """يثبّت مسار التركيب الثابت بالإعدادات (يتحدّث بس إذا تغيّر فعلاً)."""
    if not getattr(sys, "frozen", False) and not current:
        return str(getattr(settings, "install_path", "") or "")
    exe = str(current or sys.executable)
    stored = str(getattr(settings, "install_path", "") or "").strip()
    if in_versions_dir(exe):
        # شغّال من نسخة تحديث: نخلي المسار الثابت القديم إذا لسه موجود،
        # وما نكتب مسار مؤقت مكانه.
        if stored and Path(stored).is_file() and not in_versions_dir(stored):
            return stored
        return stored
    if stored != exe:
        settings.install_path = exe
        try:
            settings.save()
        except Exception:
            pass
    return exe


# --------------------------------------------------------------- الريجستري
class _WinReg:
    supported = True

    def get(self) -> str:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
                value, _ = winreg.QueryValueEx(key, VALUE_NAME)
                return str(value or "")
        except FileNotFoundError:
            return ""
        except OSError:
            return ""

    def set(self, value: str) -> bool:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, value)
        return True

    def delete(self) -> bool:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, VALUE_NAME)
        except FileNotFoundError:
            pass
        return True


class _NoRegistry:
    supported = False

    def get(self) -> str:
        return ""

    def set(self, value: str) -> bool:
        return False

    def delete(self) -> bool:
        return False


def backend():
    return _WinReg() if sys.platform.startswith("win") else _NoRegistry()


def is_supported(be=None) -> bool:
    return (be or backend()).supported


def registered(be=None) -> str:
    return (be or backend()).get()


def is_enabled(be=None) -> bool:
    return bool(registered(be))


def is_healthy(be=None, settings=None) -> bool:
    """مسجّل فعلاً وهدفه موجود ومعاه علامة الإقلاع؟"""
    value = registered(be)
    if not value:
        return False
    exe = exe_in_command(value)
    if not exe or not Path(exe).is_file():
        return False
    return BOOT_FLAG in value


# --------------------------------------------------------------- اختصار Startup
def startup_shortcut() -> Optional[Path]:
    """مسار اختصار بدء التشغيل (إذا كان موجود من نسخة قديمة)."""
    base = os.environ.get("APPDATA")
    if not base:
        return None
    return (Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            / "Startup" / SHORTCUT_NAME)


def cleanup_stale_shortcut() -> bool:
    """يشيل اختصار Startup القديم — حتى ما يفتح البرنامج مرتين مع الويندوز."""
    path = startup_shortcut()
    if path is None:
        return False
    try:
        if path.is_file():
            path.unlink()
            return True
    except OSError:
        pass
    return False


# --------------------------------------------------------------- الحالة والضبط
def status(settings=None, be=None, current: Optional[str] = None) -> dict:
    """حالة «يشتغل مع الويندوز» بنص عربي جاهز للعرض."""
    be = be or backend()
    if not be.supported:
        return {"supported": False, "registered": "", "exe": "", "healthy": False,
                "text": "هذي الميزة للويندوز بس."}
    value = be.get()
    exe = exe_in_command(value)
    healthy = bool(value) and bool(exe) and Path(exe).is_file() and BOOT_FLAG in value
    if healthy:
        text = ("يشتغل مع الويندوز ✓ — يفتح لحاله أول ما تشتغل الحاسبة، بالخلفية بلا نافذة.\n"
                "المسار المسجّل: \u200e%s\u200e" % exe)
    elif value:
        text = ("مسجّل بس المسار ما موجود (%s) — يتصلّح لحاله بأول تشغيل." % (exe or value))
    else:
        text = "لسه ما انسجّل — ينكتب لحاله بأول تشغيل."
    return {"supported": True, "registered": value, "exe": exe,
            "healthy": healthy, "text": text}


def set_enabled(enabled: bool, be=None, settings=None, current: Optional[str] = None) -> bool:
    be = be or backend()
    if not be.supported:
        return False
    if not enabled:
        return be.delete()
    exe = target_exe(settings, current)
    if not exe:
        return False
    return be.set(command_for(exe))


def refresh(settings=None, be=None, current: Optional[str] = None) -> bool:
    """يخلّي مفتاح ويندوز مطابق للمسار الثابت — ينكتب من جديد إذا اختلف أو خرب.

    يرجع True إذا المفتاح هسه صح.
    """
    global LAST_STATUS
    be = be or backend()
    if not be.supported:
        LAST_STATUS = "ما مدعوم على هذا النظام"
        return False
    if not getattr(settings, "autostart", True):
        if be.get():
            be.delete()
        LAST_STATUS = "مطفي بالإعدادات"
        return False
    exe = target_exe(settings, current)
    if not exe:
        LAST_STATUS = "ما لقينا مسار ثابت للبرنامج — المفتاح ما انكتب"
        return False
    want = command_for(exe)
    have = be.get()
    if have != want:
        try:
            be.set(want)
        except Exception as exc:  # noqa: BLE001
            LAST_STATUS = "ما انكتب المفتاح: %s" % exc
            return False
    cleanup_stale_shortcut()
    LAST_STATUS = "مسجّل ✓ على %s" % exe
    return True
