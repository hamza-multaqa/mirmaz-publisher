# -*- coding: utf-8 -*-
"""إعدادات التطبيق (تُحفظ محلياً فقط)."""
from __future__ import annotations

import dataclasses
import json
import os
import shutil
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .paths import app_data_dir, config_path

DEFAULT_SOURCE = "@Mirmaz_Commercial"
DEFAULT_HANDLE = "@mlq_tb"
DEFAULT_WHATSAPP = "07721355700"
# قناة المكتبة العامة (مكتبة الملتقى / الموصل)
DEFAULT_CHANNEL = "@m_almultaqa"

# رقم صيغة ملف الإعدادات. أي تغيير بالحقول لازم يرفعه ويضيف ترحيل بـ_migrate،
# حتى ملف قديم ينقرا ويتحدّث بدل ما ينرمى.
SCHEMA_VERSION = 5
# كم مصدر محذوف نخلّي محفوظ (عشان يرجع مثل ما كان إذا انضاف مرة ثانية)
REMEMBER_LIMIT = 10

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
    # منشورات بلا صورة (نص بس): تنشر تلقائياً مثل غيرها؟ (كانت ما تنشر أبداً)
    text_only_auto: bool = True
    publish_delay: int = 0          # دقايق الانتظار قبل النشر التلقائي (0 = فوراً)
    publish_interval: int = 120     # دقايق الفاصل بين منشور ومنشور (0 = بلا فاصل)
    # «يشتغل مع الويندوز» تلقائي دايماً (ماكو مفتاح بالإعدادات). الخانة باقية حتى
    # أي ملف إعدادات قديم ينقرا بلا مشاكل، والبرنامج يخلّيها True بكل تشغيل.
    autostart: bool = True
    autostart_chosen: bool = False

    setup_done: bool = False
    # مسار التركيب الثابت (ملف البرنامج الأصلي) — عليه ينكتب مفتاح «يشتغل مع الويندوز»
    install_path: str = ""
    # صيغة الملف المحفوظ (تنكتب مع كل حفظ، وتُقرأ عند الفتح للترحيل)
    schema_version: int = SCHEMA_VERSION
    extra: Dict[str, Any] = field(default_factory=dict)

    # -- قراءة/كتابة ------------------------------------------------------
    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        """يقرا الإعدادات. ما يرمي بيانات: إذا الملف خربان يرجع لنسخة .bak،
        وأي حقل ما يعرفه ينحفظ بـextra ويرجع ينكتب مع الحفظ الجاي."""
        p = path or config_path()
        bak = Path(str(p) + ".bak")
        data = None
        for candidate in (p, bak):
            if not candidate.is_file():
                continue
            try:
                raw = json.loads(candidate.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(raw, dict):
                data = raw
                break
        if data is None:
            return cls()

        raw_sources = data.pop("sources", None)
        if raw_sources is None:
            old = data.pop("source", None)
            raw_sources = [{"key": old}] if old else []
        if not isinstance(raw_sources, list):
            raw_sources = []
        # ترحيل من نسخة Telethon القديمة (api_id/api_hash/phone انشالت)
        old_channel_user = str(data.pop("target_username", "") or "")
        data.pop("api_id", None)
        data.pop("api_hash", None)
        data.pop("phone", None)
        data.pop("target_id", None)

        known = {f.name for f in dataclasses.fields(cls)}
        unknown = {k: v for k, v in data.items() if k not in known}
        obj = cls(**{k: v for k, v in data.items() if k in known})
        if not obj.target_channel:
            # معرّف الحساب الشخصي (@mlq_tb) مو قناة — ما نستعمله كوجهة
            obj.target_channel = (
                ("@" + old_channel_user.lstrip("@"))
                if old_channel_user and old_channel_user.lstrip("@").lower() != "mlq_tb"
                else DEFAULT_CHANNEL
            )

        good: List[Source] = []
        orphans: List[Any] = []
        for item in raw_sources:
            if isinstance(item, dict) and str(item.get("key") or "").strip():
                good.append(Source(**{k: v for k, v in item.items() if k in _SOURCE_FIELDS}))
            else:
                orphans.append(item)     # ما نرميه: نخزنه ونرجّعه بالحفظ
        obj.sources = good or [Source(key=DEFAULT_SOURCE)]

        extra = dict(obj.extra or {})
        if unknown:
            merged = dict(extra.get("_unknown") or {}) if isinstance(extra.get("_unknown"), dict) else {}
            merged.update(unknown)
            extra["_unknown"] = merged
        if orphans:
            kept = list(extra.get("_orphan_sources") or [])
            kept.extend(orphans)
            extra["_orphan_sources"] = kept[-REMEMBER_LIMIT:]
        obj.extra = extra

        try:
            from_version = int(data.get("schema_version") or 1)
        except (TypeError, ValueError):
            from_version = 1
        _migrate(obj, from_version)
        obj.schema_version = SCHEMA_VERSION
        return obj

    def save(self, path: Path | None = None) -> None:
        """يكتب الملف بأمان: نسخة احتياطية من القديم، بعدين يبدّله مرة وحدة."""
        p = path or config_path()
        with _LOCK:
            payload = asdict(self)
            extra = payload.get("extra")
            if isinstance(extra, dict):
                unknown = extra.get("_unknown")
                if isinstance(unknown, dict):
                    for key, value in unknown.items():
                        payload.setdefault(key, value)
            tmp = p.with_suffix(".tmp")
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            with tmp.open("w", encoding="utf-8") as fh:
                fh.write(text)
                fh.flush()
                try:
                    os.fsync(fh.fileno())
                except OSError:
                    pass
            if p.is_file():
                try:
                    shutil.copyfile(p, Path(str(p) + ".bak"))
                except OSError:
                    pass
            os.replace(tmp, p)

    # -- المصادر: حذف يرجع، وإضافة ترجّع اللي كان -------------------------
    def remember_source(self, src: Source) -> None:
        """يخزّن المصدر قبل حذفه: بلوكه ومعرّفه وحدّه، حتى يرجع مثل ما كان."""
        rec = {name: getattr(src, name) for name in _SOURCE_FIELDS}
        items = [r for r in (self.extra.get("removed_sources") or [])
                 if not (isinstance(r, dict) and str(r.get("key") or "").lower() == src.key.lower())]
        items.insert(0, rec)
        self.extra["removed_sources"] = items[:REMEMBER_LIMIT]

    def remembered(self, key: str) -> Optional[Dict[str, Any]]:
        want = str(key or "").strip().lower()
        if not want:
            return None
        for rec in (self.extra.get("removed_sources") or []):
            if isinstance(rec, dict) and str(rec.get("key") or "").strip().lower() == want:
                return dict(rec)
        return None

    def forget_remembered(self, key: str) -> None:
        want = str(key or "").strip().lower()
        self.extra["removed_sources"] = [
            r for r in (self.extra.get("removed_sources") or [])
            if not (isinstance(r, dict) and str(r.get("key") or "").strip().lower() == want)
        ]

    def add_source(self, key: str, label: str = "") -> Optional[Source]:
        """يضيف مصدر، وإذا كان محذوف قبل يرجع ببلوكه ومعرّفه وحدّه."""
        k = str(key or "").strip()
        if not k:
            return None
        if not k.startswith("@") and not k.lstrip("-").isdigit():
            k = "@" + k.lstrip("@")
        if any(s.key.strip().lower() == k.lower() for s in self.sources):
            return None
        rec = self.remembered(k)
        if rec:
            fields = {n: rec[n] for n in _SOURCE_FIELDS if n in rec}
            src = Source(**fields)
            src.key = k
            if label and not src.label:
                src.label = label
            self.forget_remembered(k)
        else:
            src = Source(key=k, label=label)
        self.sources.append(src)
        return src

    def remove_source(self, src: Source) -> bool:
        """يحذف مصدر ويحفظ نسخة منه. آخر مصدر ما ينحذف."""
        if len(self.sources) <= 1 or src not in self.sources:
            return False
        self.sources = [s for s in self.sources if s is not src]
        self.remember_source(src)
        return True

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
        from .bot_api import clean_base

        return clean_base(self.api_base)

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
        """المعرّف والرقم المستخدمين لهذا المصدر (وإذا ما عنده، العام).

        ما نرجع فراغ أبداً: أي قيمة فاضية أو مسافات ترجع للافتراضي، حتى ما ينشر
        منشور ببلوك تعريف فاضي.
        """
        own_handle = (src.handle or "").strip() if src else ""
        own_phone = (src.whatsapp or "").strip() if src else ""
        handle = own_handle or (self.handle or "").strip() or DEFAULT_HANDLE
        phone = own_phone or (self.whatsapp or "").strip() or DEFAULT_WHATSAPP
        return handle, phone


def _migrate(obj: "Settings", from_version: int) -> None:
    """ترحيل ملف قديم بدل رميه.

    كل تغيير بالحقول يجي هون: نقرا القديم ونكتب الجديد، وما نمسح أي شي.
    الإصدارات ١ و٢ نفس الحقول — الترقيم صار موجود بس حتى أي ترحيل جاي يكون آمن.
    """
    # تصحيح بيانات ناقصة: معرّف أو رقم فاضي = بلوك تعريف فاضي بالمنشور
    obj.handle = (obj.handle or "").strip() or DEFAULT_HANDLE
    obj.whatsapp = (obj.whatsapp or "").strip() or DEFAULT_WHATSAPP
    for src in obj.sources:
        src.handle = (src.handle or "").strip()
        src.whatsapp = (src.whatsapp or "").strip()
    # وسيط Netlify وقف (خلصت مدة التشغيل بالخطة المجانية): أي إعداد قديم يشير له
    # ينشال، فيرجع البرنامج للوسيط الجديد المدمج بالنسخة.
    try:
        from . import relay as _relay

        if _relay.is_dead(obj.api_base):
            obj.api_base = ""
    except Exception:
        pass
    if from_version < 5:
        # صار تلقائي دايماً: أي ملف قديم (حتى لو الخيار كان مطفي) ينفعّل.
        obj.autostart = True
    if from_version >= SCHEMA_VERSION:
        return
    # (ماكو ترحيل مطلوب من ١ ل٢ — الحقول القديمة تنشال بـload وهي معروفة.)
    return


def _safe_tag(text: str) -> str:
    keep = "".join(ch if (ch.isalnum() or ch in "._-") else "-" for ch in str(text or "").strip())
    return keep.strip("-") or "backup"


def snapshot_data(tag: str, keep: int = 3) -> Optional[Path]:
    """نسخة أمان من الإعدادات والسجل قبل أول تشغيل لنسخة جديدة.

    تنعمل مرة وحدة لكل رقم نسخة، ونخلي آخر `keep` نسخ بس.
    """
    base = app_data_dir()
    folder = base / "backups" / _safe_tag(tag)
    if folder.is_dir():
        return folder
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    copied = False
    for name in ("settings.json", "settings.json.bak", "history.db"):
        src = base / name
        if not src.is_file():
            continue
        try:
            shutil.copy2(src, folder / name)
            copied = True
        except OSError:
            pass
    if not copied:
        try:
            folder.rmdir()
        except OSError:
            pass
        return None
    _prune_snapshots(base / "backups", keep)
    return folder


def _prune_snapshots(root: Path, keep: int) -> None:
    try:
        folders = [d for d in root.iterdir() if d.is_dir()]
    except OSError:
        return
    folders.sort(key=lambda d: d.stat().st_mtime if d.exists() else 0, reverse=True)
    for old in folders[keep:]:
        try:
            shutil.rmtree(old)
        except OSError:
            pass
