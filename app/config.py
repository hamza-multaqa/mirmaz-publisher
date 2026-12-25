# -*- coding: utf-8 -*-
"""إعدادات التطبيق (تُحفظ محلياً فقط)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .paths import config_path

DEFAULT_SOURCE = "@Mirmaz_Commercial"
DEFAULT_HANDLE = "@mlq_tb"
DEFAULT_WHATSAPP = "07721355700"


@dataclass
class Source:
    """حساب مصدر (منصة) ينزل منها المنشورات."""

    key: str = ""                 # @username أو id
    label: str = ""               # اسم للعرض
    enabled: bool = True
    handle: str = ""              # اختياري: معرّف خاص بهذا المصدر
    whatsapp: str = ""            # اختياري: رقم خاص بهذا المصدر

    def display(self) -> str:
        return self.label or self.key.lstrip("@")


@dataclass
class Settings:
    api_id: int = 0
    api_hash: str = ""
    phone: str = ""

    sources: List[Source] = field(default_factory=lambda: [Source(key=DEFAULT_SOURCE)])

    # الوجهة: True = تجي المنشورات للمستخدم نفسه (الرسائل المحفوظة)، False = القناة
    send_to_me: bool = True

    # قناة النشر (حالياً واحدة، والنشر داخلياً يقبل قائمة)
    target_id: int = 0
    target_title: str = ""
    target_username: str = ""

    handle: str = DEFAULT_HANDLE
    whatsapp: str = DEFAULT_WHATSAPP

    auto_publish: bool = False
    autostart: bool = False

    setup_done: bool = False
    extra: Dict[str, Any] = field(default_factory=dict)

    # -- قراءة/كتابة ------------------------------------------------------
    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        p = path or config_path()
        if not p.exists():
            return cls()
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return cls()
        raw_sources = data.pop("sources", None)
        if raw_sources is None:
            old = data.pop("source", None)
            raw_sources = [{"key": old}] if old else []
        known = {f for f in cls().__dataclass_fields__}  # type: ignore[attr-defined]
        obj = cls(**{k: v for k, v in data.items() if k in known})
        obj.sources = [
            Source(**{k: v for k, v in s.items() if k in Source.__dataclass_fields__})
            for s in raw_sources
            if isinstance(s, dict) and s.get("key")
        ] or [Source(key=DEFAULT_SOURCE)]
        return obj

    def save(self, path: Path | None = None) -> None:
        p = path or config_path()
        tmp = p.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp, p)

    # -- مساعدات ----------------------------------------------------------
    def has_credentials(self) -> bool:
        return bool(self.api_id and self.api_hash)

    def target_label(self) -> str:
        return self.target_title or self.target_username or (
            str(self.target_id) if self.target_id else ""
        )

    def targets(self) -> List[Dict[str, Any]]:
        """قنوات النشر. حالياً واحدة، والبنية تقبل أكثر."""
        if not (self.target_id or self.target_username):
            return []
        return [{
            "id": int(self.target_id or 0),
            "username": self.target_username or "",
            "title": self.target_title or "",
        }]

    def destination_label(self) -> str:
        """نص الوجهة اللي يشوفه المستخدم."""
        if self.send_to_me:
            return "أرسلها إليّ"
        return self.target_label() or "القناة"

    def enabled_sources(self) -> List[Source]:
        return [s for s in self.sources if s.enabled and s.key.strip()]

    def contact_for(self, src: Optional[Source]) -> tuple[str, str]:
        """المعرّف والرقم المستخدمين لهذا المصدر (وإذا ما عنده، العام)."""
        handle = (src.handle if src and src.handle else self.handle) or DEFAULT_HANDLE
        phone = (src.whatsapp if src and src.whatsapp else self.whatsapp) or DEFAULT_WHATSAPP
        return handle, phone
