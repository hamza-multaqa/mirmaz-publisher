# -*- coding: utf-8 -*-
"""مسارات التطبيق والتسجيل."""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

APP_DIR_NAME = "MultaqaPublisher"
APP_TITLE = "ناشر الملتقى"
APP_VERSION = "1.4.8"


def app_data_dir() -> Path:
    base = os.environ.get("APPDATA")
    if base:
        p = Path(base) / APP_DIR_NAME
    else:
        p = Path.home() / ".local" / "share" / APP_DIR_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def logs_dir() -> Path:
    p = app_data_dir() / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_path() -> Path:
    return app_data_dir() / "settings.json"


def db_path() -> Path:
    return app_data_dir() / "history.db"


def session_path() -> Path:
    return app_data_dir() / "account"


def resource_dir() -> Path:
    """مجلد الملفات المرفقة (خطوط، أيقونة) داخل الـ exe أو المشروع."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def fonts_dir() -> Path:
    return resource_dir() / "fonts"


def assets_dir() -> Path:
    return resource_dir() / "assets"


def setup_logging() -> logging.Logger:
    logger = logging.getLogger("mirmaz")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s  %(levelname)-7s  %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = RotatingFileHandler(
        logs_dir() / "app.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8"
    )
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    if sys.stderr is not None:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        logger.addHandler(sh)
    return logger
