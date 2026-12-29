# -*- coding: utf-8 -*-
"""إعدادات التطبيق (تُحفظ محلياً فقط)."""
from __future__ import annotations

import dataclasses
import json
import os
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .paths import config_path

DEFAULT_SOURCE = "@Mirmaz_Commercial"
DEFAULT_HANDLE = "@mlq_tb"
DEFAULT_WHATSAPP = "07721355700"
# قناة المكتبة العامة (مكتبة الملتقى / الموصل)
DEFAULT_CHANNEL = "@m_almultaqa"

_LOCK = threading.RLock()


@dataclass
class Source:
    """حساب مصدر (منصة) تنزل منه المنشورات."""

    key: str = ""                 # @username أو id رقمي
    label: str = ""               # اسم للعرض
    enabled: bool = True
    handle: str = ""              # اختياري: معرّف خاص بهذا المصدر
    whatsapp: str = ""            # اختياري: رقم خاص بهذا المصدر
    # بلوك التعريف اللي ينضاف بنهاية المنشورات اللي ما بيها فراغات (مثل أبواب).
    # فاضي = البلوك الافتراضي، وappend_block=False يعني لا تضيف شي.
    block: str = ""
    append_block: bool = True
    # حد النشر لهذا المصدر: كم منشور ينشر بالمدة المحددة (0 = بلا حد)
    limit_count: int = 0
    limit_period: str = "day"     # day = باليوم، month = بالشهر

    def display(self) -> str:
        return self.label or self.key.lstrip("@")

    def limit(self) -> int:
        try:
            return max(0, min(int(self.limit_count or 0), 999))
        except Exception:
            return 0

    def period(self) -> str:
        return "month" if str(self.limit_period) == "month" else "day"

    def limit_label(self) -> str:
        """نص قصير للعرض: «٢ باليوم» أو فاضي إذا بلا حد."""
        n = self.limit()
        if not n:
            return ""
        return "%d بال%s" % (n, "يوم" if self.period() == "day" else "شهر")


_SOURCE_FIELDS = {f.name for f in dataclasses.fields(Source)}


@dataclass
class Settings:
    # توكن البوت (محلي فقط، ما ينكتب باللوق ولا يطلع بأي رسالة)
    bot_token: str = ""

    # الربط بحساب المستخدم (يوصل من تليكرام نفسه، مو من المستخدم)
    business_connection_id: str = ""
    user_chat_id: int = 0
    connection_enabled: bool = False
    bot_username: str = ""

    sources: List[Source] = field(default_factory=lambda: [Source(key=DEFAULT_SOURCE)])

    # الوجهة: True = تجي المنشورات للمستخدم نفسه، False = القناة
    send_to_me: bool = True

    target_channel: str = DEFAULT_CHANNEL      # @username أو -100xxxx
    target_title: str = ""

    handle: str = DEFAULT_HANDLE
    whatsapp: str = DEFAULT_WHATSAPP

    # عنوان API (فاضي = تليكرام الرسمي). يحتاجها بس اللي يمرّ من سيرفر وسيط.
    api_base: str = ""

    # الشبكة: auto = بروكسي ويندوز، direct = بلا بروكسي، manual = اللي مكتوب تحت
    proxy_mode: str = "auto"
    proxy_url: str = ""
    proxy_user: str = ""
    proxy_pass: str = ""

    auto_publish: bool = False
    publish_delay: int = 0          # دقايق الانتظار قبل النشر التلقائي (0 = فوراً)
    publish_interval: int = 120     # دقايق الفاصل بين منشور ومنشور (0 = بلا فاصل)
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
        if not isinstance(data, dict):
            return cls()
        raw_sources = data.pop("sources", None)
        if raw_sources is None:
            old = data.pop("source", None)
            raw_sources = [{"key": old}] if old else []
        # ترحيل من نسخة Telethon القديمة (api_id/api_hash/phone انشالت)
        old_channel_user = str(data.pop("target_username", "") or "")
        data.pop("api_id", None)
        data.pop("api_hash", None)
        data.pop("phone", None)
        data.pop("target_id", None)
        known = {f.name for f in dataclasses.fields(cls)}
        obj = cls(**{k: v for k, v in data.items() if k in known})
        if not obj.target_channel:
            # معرّف الحساب الشخصي (@mlq_tb) مو قناة — ما نستعمله كوجهة
            obj.target_channel = (
                ("@" + old_channel_user.lstrip("@"))
                if old_channel_user and old_channel_user.lstrip("@").lower() != "mlq_tb"
                else DEFAULT_CHANNEL
            )
        obj.sources = [
            Source(**{k: v for k, v in s.items() if k in _SOURCE_FIELDS})
            for s in raw_sources
            if isinstance(s, dict) and s.get("key")
        ] or [Source(key=DEFAULT_SOURCE)]
        return obj

    def save(self, path: Path | None = None) -> None:
        p = path or config_path()
        with _LOCK:
            tmp = p.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8"
            )
            os.replace(tmp, p)

    # -- مساعدات ----------------------------------------------------------
    def delay_minutes(self) -> int:
        """تأخير النشر بالدقايق (0 = فوراً). محصور بين 0 و1440."""
        try:
            v = int(self.publish_delay or 0)
        except Exception:
            v = 0
        return max(0, min(v, 1440))

    def interval_minutes(self) -> int:
        """الفاصل بين المنشورات بالدقايق. الافتراضي ١٢٠ (كل ساعتين)، 0 = بلا فاصل."""
        try:
            v = int(self.publish_interval if self.publish_interval is not None else 120)
        except Exception:
            v = 120
        return max(0, min(v, 1440))

    def has_bot(self) -> bool:
        return bool(self.bot_token.strip())

    def has_connection(self) -> bool:
        return bool(self.business_connection_id) and bool(self.connection_enabled)

    def channel_clean(self) -> str:
        v = (self.target_channel or "").strip()
        if v.startswith("https://t.me/"):
            v = "@" + v[len("https://t.me/"):].strip("/")
        elif v.startswith("t.me/"):
            v = "@" + v[len("t.me/"):].strip("/")
        if v and not v.startswith("@") and not v.startswith("-") and not v.lstrip("-").isdigit():
            v = "@" + v
        return v

    def target_label(self) -> str:
        return self.target_title or self.channel_clean() or "ما مختارة"

    def destination_label(self) -> str:
        if self.send_to_me:
            return "أرسلها إليّ"
        return self.target_label()

    def enabled_sources(self) -> List[Source]:
        return [s for s in self.sources if s.enabled and s.key.strip()]

    def source_keys(self) -> List[str]:
        return [s.key.strip().lstrip("@").lower() for s in self.enabled_sources()]

    def api_base_clean(self) -> str:
        from .bot_api import API_BASE, clean_base

        raw = (self.api_base or "").strip()
        fixed = clean_base(raw)
        if raw and fixed == API_BASE and not raw.rstrip("/").lower().startswith("https://"):
            return API_BASE
        return fixed

    def proxy_config(self):
        """إعداد البروكسي الفعلي حسب الوضع المختار."""
        from . import proxy as proxymod

        if self.proxy_mode == "direct":
            return proxymod.ProxyConfig()
        if self.proxy_mode == "manual":
            return proxymod.parse(self.proxy_url, self.proxy_user, self.proxy_pass)
        url = proxymod.system_proxy()
        return proxymod.ProxyConfig(url=url, username=self.proxy_user, password=self.proxy_pass)

    def proxy_label(self) -> str:
        cfg = self.proxy_config()
        if cfg.url:
            return cfg.label()
        if self.proxy_mode == "auto":
            return "مباشر (ماكو بروكسي بويندوز)"
        return "مباشر"

    def contact_for(self, src: Optional[Source]) -> tuple[str, str]:
        """المعرّف والرقم المستخدمين لهذا المصدر (وإذا ما عنده، العام)."""
        handle = (src.handle if src and src.handle else self.handle) or DEFAULT_HANDLE
        phone = (src.whatsapp if src and src.whatsapp else self.whatsapp) or DEFAULT_WHATSAPP
        return handle, phone
