# -*- coding: utf-8 -*-
"""التشغيل مع الويندوز (سجل ويندوز فقط)."""
from __future__ import annotations

import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "MultaqaPublisher"


def _command() -> str:
    if getattr(sys, "frozen", False):
        return '"%s"' % sys.executable
    exe = sys.executable
    script = sys.argv[0] if sys.argv and sys.argv[0].endswith(".py") else ""
    if script:
        return '"%s" "%s"' % (exe, script)
    return '"%s"' % exe


def is_supported() -> bool:
    return sys.platform.startswith("win")


def is_enabled() -> bool:
    if not is_supported():
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return bool(value)
    except Exception:
        return False


def set_enabled(enabled: bool) -> bool:
    if not is_supported():
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, _command())
            else:
                try:
                    winreg.DeleteValue(key, VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False
