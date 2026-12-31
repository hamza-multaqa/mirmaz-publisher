# -*- coding: utf-8 -*-
"""التشغيل مع الويندوز: مفتاح HKCU\\...\\Run، ويصلّح نفسه بعد كل تحديث.

المشكلة اللي كان بيها: البرنامج يسجّل مسار الـexe الشغّال مرة وحدة. بعد التحديث
البرنامج يشتغل من مجلد versions، والمسار القديم يمكن ينمسح — فيبقى مفتاح
ويندوز يشير لملف ماكو، والبرنامج ما يفتح مع الويندوز بلا ما يشتكي.
هسه: المسار الثابت (ملف المستخدم الأصلي) ينحفظ بالإعدادات، والمفتاح ينكتب من
جديد بكل تشغيل إذا اختلف أو إذا الهدف ماكو.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from .paths import app_data_dir

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "MultaqaPublisher"
BOOT_FLAG = "--boot"        # يعني: افتح بالخلفية بلا نافذة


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


def in_versions_dir(exe: str) -> bool:
    """الـexe جاي من مجلد نسخ التحديث (يعني مسار مؤقت ينمسح)؟"""
    try:
        path = Path(exe).resolve()
        root = (app_data_dir() / "versions").resolve()
        return root in path.parents
    except Exception:
        return False


def target_exe(settings=None, current: Optional[str] = None) -> str:
    """الـexe اللي لازم يفتح مع الويندوز.

    نفضّل المسار الثابت (ملف المستخدم)، وإذا ماكو نستعمل الـexe الشغّال.
    """
    stored = str(getattr(settings, "install_path", "") or "").strip()
    if stored and Path(stored).is_file():
        return stored
    return current or (sys.executable if getattr(sys, "frozen", False) else sys.executable)


def remember_install(settings, current: Optional[str] = None) -> str:
    """يثبّت مسار التركيب الثابت بالإعدادات (يتحدّث بس إذا تغيّر فعلاً)."""
    exe = current or sys.executable
    if not getattr(sys, "frozen", False) and not current:
        return str(getattr(settings, "install_path", "") or "")
    stored = str(getattr(settings, "install_path", "") or "").strip()
    if in_versions_dir(exe):
        # شغّال من نسخة تحديث: نخلي المسار الثابت القديم إذا لسه موجود
        if stored and Path(stored).is_file():
            return stored
    if stored != str(exe):
        settings.install_path = str(exe)
        try:
            settings.save()
        except Exception:
            pass
    return str(exe)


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
    """مسجّل فعلاً وهدفه موجود؟ (المفتاح القديم كان يشير لملف ممسوح)"""
    value = registered(be)
    if not value:
        return False
    exe = exe_in_command(value)
    if not exe or not Path(exe).is_file():
        return False
    return BOOT_FLAG in value


def set_enabled(enabled: bool, be=None, settings=None, current: Optional[str] = None) -> bool:
    be = be or backend()
    if not be.supported:
        return False
    if not enabled:
        return be.delete()
    exe = target_exe(settings, current)
    return be.set(command_for(exe))


def refresh(settings, be=None, current: Optional[str] = None) -> bool:
    """يخلّي مفتاح ويندوز مطابق للإعدادات — ينكتب من جديد إذا اختلف أو خرب.

    يرجع True إذا المفتاح هسه صح.
    """
    be = be or backend()
    if not be.supported:
        return False
    if not getattr(settings, "autostart", False):
        if be.get():
            be.delete()
        return False
    exe = target_exe(settings, current)
    want = command_for(exe)
    have = be.get()
    if have == want and Path(exe).is_file():
        return True
    return be.set(want)
