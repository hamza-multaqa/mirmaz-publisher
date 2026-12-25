# -*- coding: utf-8 -*-
"""الاتصال بتليكرام (حساب المستخدم نفسه) داخل خيط منفصل."""
from __future__ import annotations

import asyncio
import io
import logging
import threading
import traceback
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QThread, Signal
from telethon import TelegramClient, errors, events
from telethon.tl.types import PeerChannel

from .caption import build_caption, rebase_entities
from .config import Settings, Source

CATCHUP_LIMIT = 50
from .paths import app_data_dir, session_path
from .store import FAILED, HELD, SENDING, UNKNOWN, Store

log = logging.getLogger("mirmaz.telegram")

AR_ERRORS = {
    "ChatWriteForbiddenError": "ما عندك صلاحية نشر بهذي القناة. اختر قناة أنت أدمن بيها.",
    "ChannelPrivateError": "القناة خاصة أو الحساب مو عضو بيها.",
    "UserNotParticipantError": "الحساب مو عضو بالقناة.",
    "AuthKeyUnregisteredError": "الجلسة انتهت. سجّل دخول من جديد.",
    "SessionRevokedError": "الجلسة انتهت. سجّل دخول من جديد.",
    "PhoneCodeInvalidError": "الكود غلط.",
    "PhoneCodeExpiredError": "الكود انتهى وقته. اطلب كود جديد.",
    "PasswordHashInvalidError": "باسورد التحقق بخطوتين غلط.",
    "FloodWaitError": "تليكرام طلب انتظار. جرّب بعد شوية.",
    "ApiIdInvalidError": "api_id أو api_hash غلط.",
    "PhoneNumberInvalidError": "رقم الهاتف غلط. اكتبه مع رمز الدولة مثل 9647xxxxxxxxx",
}


def ar_error(exc: Exception) -> str:
    name = type(exc).__name__
    if name == "FloodWaitError":
        secs = getattr(exc, "seconds", 0)
        return "تليكرام طلب انتظار %d ثانية قبل المحاولة." % secs
    if name in AR_ERRORS:
        return AR_ERRORS[name]
    return "%s: %s" % (name, exc)


class TelegramWorker(QThread):
    sig_state = Signal(str, str)      # connecting / online / offline / need_login / error
    sig_code_sent = Signal(str)       # نص توضيحي
    sig_need_password = Signal()
    sig_login_ok = Signal(str)        # اسم الحساب
    sig_error = Signal(str)
    sig_channels = Signal(list)
    sig_item = Signal(dict)           # عنصر جديد بالسجل
    sig_post = Signal(dict)           # نتيجة محاولة نشر
    sig_preview = Signal(dict)        # معاينة جاهزة (زر الاختبار)
    sig_source = Signal(str)          # اسم الحساب المصدر
    sig_me = Signal(str)

    def __init__(self, settings: Settings, store: Store):
        super().__init__()
        self.settings = settings
        self.store = store
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._client: Optional[TelegramClient] = None
        self._ready = threading.Event()
        self._phone_code_hash: Optional[str] = None
        self._pending_phone: str = ""
        self._source_entity = None
        self._source_id: Optional[int] = None
        self._sources_by_id: Dict[int, Source] = {}
        self._entities: Dict[int, Any] = {}
        self._target_entity = None
        self._stopping = False

    # ------------------------------------------------------------------
    # تشغيل الخيط
    # ------------------------------------------------------------------
    def run(self) -> None:  # noqa: D401
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._ready.set()
        try:
            self._loop.run_forever()
        finally:
            try:
                self._loop.close()
            except Exception:
                pass

    def _submit(self, coro, tag: str = "") -> None:
        if not self._loop:
            return

        async def _wrap():
            try:
                await coro
            except Exception as exc:  # noqa: BLE001
                log.error("خطأ %s: %s\n%s", tag, exc, traceback.format_exc())
                self.sig_error.emit(ar_error(exc))

        asyncio.run_coroutine_threadsafe(_wrap(), self._loop)

    # ------------------------------------------------------------------
    # إنشاء العميل / الدخول
    # ------------------------------------------------------------------
    async def _ensure_client(self) -> TelegramClient:
        if self._client is not None:
            return self._client
        s = self.settings
        self._client = TelegramClient(
            str(session_path()),
            int(s.api_id),
            s.api_hash,
            loop=self._loop,
            connection_retries=None,
            retry_delay=5,
            auto_reconnect=True,
            catch_up=True,
        )
        return self._client

    async def _connect(self, allow_login_prompt: bool = True) -> None:
        self.sig_state.emit("connecting", "جاري الاتصال بتليكرام…")
        client = await self._ensure_client()
        try:
            await client.connect()
        except Exception as exc:  # noqa: BLE001
            log.error("connect فشل: %s", exc)
            self.sig_state.emit("offline", ar_error(exc))
            return
        if not await client.is_user_authorized():
            self.sig_state.emit("need_login", "الحساب مو مسجّل دخول بعد.")
            return
        me = await client.get_me()
        name = " ".join(x for x in [getattr(me, "first_name", ""), getattr(me, "last_name", "")] if x)
        handle = ("@" + me.username) if getattr(me, "username", None) else str(me.id)
        self.sig_me.emit(("%s (%s)" % (name, handle)).strip())
        self.sig_login_ok.emit(name or handle)
        await self._after_login()
        self.sig_state.emit("online", "متصل")
        self._install_handler()
        if not self._stopping:
            await self._catch_up()
        if not self._stopping:
            asyncio.ensure_future(self._watchdog())

    async def _after_login(self) -> None:
        await self._resolve_sources()
        await self._resolve_target()

    async def _resolve_sources(self) -> None:
        """يحلّل كل حسابات المصدر المسجّلة (قائمة، مو واحد)."""
        client = self._client
        if client is None:
            return
        found: Dict[int, Source] = {}
        entities: Dict[int, Any] = {}
        names = []
        for src in self.settings.enabled_sources():
            key = (src.key or "").strip()
            if not key:
                continue
            entity = None
            for attempt in (key, key.lstrip("@"), key.replace(" ", "")):
                try:
                    entity = await client.get_entity(attempt)
                    break
                except Exception:
                    entity = None
            if entity is None:
                log.warning("ما لكيت المصدر %s", key)
                continue
            eid = int(getattr(entity, "id", 0) or 0)
            if not eid:
                continue
            title = (
                " ".join(
                    x for x in [getattr(entity, "first_name", ""), getattr(entity, "last_name", "")]
                    if x
                )
                or getattr(entity, "title", "")
                or getattr(entity, "username", "")
                or key
            )
            if not src.label:
                src.label = title
            found[eid] = src
            entities[eid] = entity
            names.append(src.display())
        self._sources_by_id = found
        self._entities = entities
        if found:
            first_id = next(iter(found))
            self._source_id = first_id
            self._source_entity = entities[first_id]
            self.sig_source.emit("، ".join(names))
        else:
            self._source_id = None
            self._source_entity = None
            self.sig_source.emit("ماكو حساب مصدر محدد")

    async def _resolve_target(self) -> None:
        s = self.settings
        client = self._client
        self._target_entity = None
        if not (s.target_id or s.target_username):
            return
        candidates: List[Any] = []
        if s.target_username:
            candidates.append(s.target_username.lstrip("@"))
        if s.target_id:
            candidates.append(int(s.target_id))
            candidates.append(PeerChannel(int(s.target_id)))
        for cand in candidates:
            try:
                self._target_entity = await client.get_entity(cand)
                return
            except Exception:
                continue
        self.sig_state.emit("online", "القناة مو ملگاية. اخترها من جديد.")

    # ------------------------------------------------------------------
    # أوامر من الواجهة
    # ------------------------------------------------------------------
    def start_connect(self) -> None:
        self._ready.wait(5)
        self._submit(self._connect(), "connect")

    def request_code(self, api_id: int, api_hash: str, phone: str) -> None:
        self.settings.api_id = int(api_id)
        self.settings.api_hash = api_hash.strip()
        self.settings.phone = phone.strip()
        self._ready.wait(5)
        self._submit(self._request_code(), "request_code")

    async def _request_code(self) -> None:
        self.sig_state.emit("connecting", "جاري إرسال الكود…")
        client = await self._ensure_client()
        if not client.is_connected():
            await client.connect()
        try:
            sent = await client.send_code_request(self.settings.phone)
            self._phone_code_hash = sent.phone_code_hash
        except errors.FloodWaitError as exc:
            self.sig_state.emit("need_login", ar_error(exc))
            return
        except Exception as exc:  # noqa: BLE001
            self.sig_state.emit("need_login", ar_error(exc))
            return
        self.sig_state.emit("need_code", "انرسل الكود. شوف تليكرام على تلفونك.")
        self.sig_code_sent.emit(self.settings.phone)

    def submit_code(self, code: str) -> None:
        self._submit(self._submit_code(code.strip()), "submit_code")

    async def _submit_code(self, code: str) -> None:
        client = self._client
        if client is None:
            self.sig_error.emit("ماكو اتصال. ابدأ من جديد.")
            return
        try:
            await client.sign_in(
                phone=self.settings.phone, code=code, phone_code_hash=self._phone_code_hash
            )
        except errors.SessionPasswordNeededError:
            self.sig_state.emit("need_password", "الحساب عليه تحقق بخطوتين.")
            self.sig_need_password.emit()
            return
        except errors.PhoneCodeInvalidError:
            self.sig_error.emit(AR_ERRORS["PhoneCodeInvalidError"])
            return
        except errors.PhoneCodeExpiredError:
            self.sig_error.emit(AR_ERRORS["PhoneCodeExpiredError"])
            return
        except Exception as exc:  # noqa: BLE001
            self.sig_error.emit(ar_error(exc))
            return
        await self._finish_login()

    def submit_password(self, password: str) -> None:
        self._submit(self._submit_password(password), "submit_password")

    async def _submit_password(self, password: str) -> None:
        client = self._client
        try:
            await client.sign_in(password=password)
        except errors.PasswordHashInvalidError:
            self.sig_error.emit(AR_ERRORS["PasswordHashInvalidError"])
            return
        except Exception as exc:  # noqa: BLE001
            self.sig_error.emit(ar_error(exc))
            return
        await self._finish_login()

    async def _finish_login(self) -> None:
        me = await self._client.get_me()
        name = " ".join(x for x in [getattr(me, "first_name", ""), getattr(me, "last_name", "")] if x)
        handle = ("@" + me.username) if getattr(me, "username", None) else str(me.id)
        self.sig_me.emit(("%s (%s)" % (name, handle)).strip())
        self.sig_login_ok.emit(name or handle)
        await self._after_login()
        self._install_handler()
        self.sig_state.emit("online", "متصل")
        if not self._stopping:
            asyncio.ensure_future(self._watchdog())

    def refresh_channels(self) -> None:
        self._submit(self._list_channels(), "channels")

    async def _list_channels(self) -> None:
        client = self._client
        if client is None:
            return
        out: List[Dict[str, Any]] = []
        try:
            async for dialog in client.iter_dialogs(limit=None):
                ent = dialog.entity
                if not dialog.is_channel:
                    continue
                is_admin = bool(
                    getattr(ent, "creator", False) or getattr(ent, "admin_rights", None)
                )
                if not is_admin:
                    continue
                out.append(
                    {
                        "id": int(ent.id),
                        "title": dialog.name or "",
                        "username": getattr(ent, "username", "") or "",
                        "broadcast": bool(getattr(ent, "broadcast", False)),
                    }
                )
        except Exception as exc:  # noqa: BLE001
            self.sig_error.emit(ar_error(exc))
        out.sort(key=lambda d: d["title"])
        self.sig_channels.emit(out)

    def load_last_post(self) -> None:
        self._submit(self._load_last_post(), "last_post")

    async def _load_last_post(self) -> None:
        client = self._client
        entity = self._source_entity
        if client is None or entity is None:
            self.sig_error.emit("حساب المصدر مو محدد.")
            return
        try:
            msgs = await client.get_messages(entity, limit=10)
        except Exception as exc:  # noqa: BLE001
            self.sig_error.emit(ar_error(exc))
            return
        target = None
        for m in msgs:
            if m and m.message:
                target = m
                break
        if target is None:
            self.sig_error.emit("ما لكيت رسالة أخيرة عند الحساب المصدر.")
            return
        src = self._sources_by_id.get(int(getattr(entity, "id", 0) or 0))
        data = await self._prepare(target, src, save_thumb=True)
        self.sig_preview.emit(data)

    def publish(self, key: str, msg_id: int, manual: bool = True) -> None:
        self._submit(self._publish(key, int(msg_id), manual), "publish")

    def set_settings(self, settings: Settings) -> None:
        self.settings = settings
        self._submit(self._resolve_sources(), "sources")
        self._submit(self._resolve_target(), "target")

    def logout(self) -> None:
        self._submit(self._logout(), "logout")

    async def _logout(self) -> None:
        try:
            if self._client:
                await self._client.log_out()
        except Exception:
            pass
        self.sig_state.emit("need_login", "تم تسجيل الخروج.")

    def stop(self) -> None:
        self._stopping = True

        async def _bye():
            try:
                if self._client:
                    await self._client.disconnect()
            except Exception:
                pass
            self._loop.stop()

        self._submit(_bye(), "stop")

    # ------------------------------------------------------------------
    # الرسائل والنشر
    # ------------------------------------------------------------------
    async def _catch_up(self) -> None:
        """يجيب اللي وصل والمكتبة مسكّرة: آخر 50 رسالة لكل مصدر، الأقدم أول."""
        client = self._client
        if client is None or not self._sources_by_id:
            return
        self.sig_state.emit("catching", "جاري جلب اللي وصل وانت مسكّر…")
        total = 0
        for eid, src in list(self._sources_by_id.items()):
            entity = self._entities.get(eid)
            if entity is None:
                continue
            try:
                msgs = await client.get_messages(entity, limit=CATCHUP_LIMIT)
            except Exception as exc:  # noqa: BLE001
                log.warning("catch-up فشل لـ %s: %s", src.key, exc)
                continue
            msgs = list(msgs or [])
            found = 0
            for msg in reversed(msgs):  # الأقدم أول
                try:
                    if getattr(msg, "out", False):
                        continue
                    if not (msg.message or msg.media):
                        continue
                    key = "%s:%s" % (msg.chat_id, msg.id)
                    if self.store.is_known(key):
                        continue
                    when = None
                    if getattr(msg, "date", None):
                        when = msg.date.astimezone().strftime("%Y-%m-%d %H:%M:%S")
                    await self._handle_incoming(msg, src, auto_ok=False, arrived_at=when)
                    found += 1
                except Exception as exc:  # noqa: BLE001
                    log.error("catch-up عنصر فشل %s: %s", getattr(msg, "id", "?"), exc)
            log.info("catch-up %s: فحص %d رسالة، %d جديدة", src.key, len(msgs), found)
            total += found
        log.info("catch-up خلص: %d منشور جديد بالانتظار", total)
        if total:
            self.sig_state.emit("online", "متصل — وصل %d منشور وانت مسكّر." % total)

    def _install_handler(self) -> None:
        if self._client is None or getattr(self, "_handler_on", False):
            return
        self._handler_on = True

        @self._client.on(events.NewMessage(incoming=True))
        async def _on_new(event):  # noqa: ANN001
            try:
                if not event.is_private:
                    return
                src = self._sources_by_id.get(int(event.sender_id or 0))
                if src is None:
                    return
                await self._handle_incoming(event.message, src)
            except Exception as exc:  # noqa: BLE001
                log.error("handler: %s\n%s", exc, traceback.format_exc())
                self.sig_error.emit(ar_error(exc))

    async def _handle_incoming(self, msg, src: Source, auto_ok: bool = True,
                               arrived_at: Optional[str] = None) -> None:
        key = "%s:%s" % (msg.chat_id, msg.id)
        if self.store.is_known(key):
            log.info("تكرار متجاهَل %s", key)
            return
        data = await self._prepare(msg, src, save_thumb=True)
        if not data.get("text_final"):
            data["note"] = "الرسالة بدون نص."
        auto = auto_ok and bool(self.settings.auto_publish) and bool(msg.media)
        self.store.add(
            key, int(msg.chat_id), int(msg.id), data["text_original"], data["text_final"],
            status=HELD, auto=auto, source_key=src.key, source_label=src.display(),
            arrived_at=arrived_at,
        )
        if data.get("media_path"):
            self.store.set_media(key, data["media_path"])
        data["key"] = key
        data["msg_id"] = int(msg.id)
        data["status"] = HELD
        log.info("وصل منشور جديد %s (تلقائي=%s)", key, auto)
        self.sig_item.emit(data)
        if auto:
            await self._publish(key, int(msg.id), manual=False)

    async def _prepare(self, msg, src: Optional[Source] = None, save_thumb: bool = False) -> Dict[str, Any]:
        text = msg.message or ""
        handle, phone = self.settings.contact_for(src)
        final = build_caption(text, handle, phone)
        data = {
            "key": "%s:%s" % (msg.chat_id, msg.id),
            "msg_id": int(msg.id),
            "chat_id": int(msg.chat_id),
            "text_original": text,
            "text_final": final,
            "has_media": bool(msg.media),
            "source_key": getattr(src, "key", "") or "",
            "source_label": src.display() if src else "",
            "media_path": None,
            "date": msg.date.strftime("%Y-%m-%d %H:%M") if msg.date else "",
        }
        if save_thumb and msg.media:
            try:
                path = app_data_dir() / "media"
                path.mkdir(exist_ok=True)
                target = path / ("%s_%s.jpg" % (msg.chat_id, msg.id))
                await self._client.download_media(msg, file=str(target))
                data["media_path"] = str(target)
            except Exception as exc:  # noqa: BLE001
                log.warning("تعذّر تنزيل الصورة: %s", exc)
        return data

    def _source_for_key(self, key: Optional[str]) -> Optional[Source]:
        for src in self.settings.enabled_sources():
            if src.key == key:
                return src
        return None

    async def _target_entities(self, targets=None) -> List[Any]:
        """قنوات النشر كقائمة — حالياً واحدة من الإعدادات."""
        if self._client is None:
            return []
        if targets:
            out = []
            for t in targets:
                if t == "me":
                    out.append("me")
                    continue
                try:
                    out.append(await self._client.get_entity(t))
                except Exception:
                    continue
            if out:
                return out
        if self._target_entity is None:
            await self._resolve_target()
        return [self._target_entity] if self._target_entity is not None else []

    async def _publish(self, key: str, msg_id: int, manual: bool = True,
                       targets=None) -> None:
        result = {"key": key, "status": FAILED, "error": None, "posted_msg_id": None}
        if self._client is None:
            result["error"] = "ماكو اتصال بتليكرام."
            self.sig_post.emit(result)
            return

        if targets is None and self.settings.send_to_me:
            targets = ["me"]  # الوجهة الافتراضية: رسائلي المحفوظة، مو القناة
        entities = await self._target_entities(targets)
        if not entities:
            result["error"] = "ما مختارة وجهة نشر."
            self.store.finish(key, FAILED, error=result["error"])
            self.sig_post.emit(result)
            return

        self.store.mark_sending(key)  # قبل أي شي: ما ننشر مرتين
        row = self.store.get(key) or {}
        chat_id = int(row.get("chat_id") or 0) or (self._source_id or 0)
        src = self._source_for_key(row.get("source_key"))
        try:
            msg = await self._client.get_messages(chat_id, ids=msg_id)
            if not msg:
                raise RuntimeError("الرسالة مو موجودة عند المصدر.")
            data = await self._prepare(msg, src)
            handle, phone = self.settings.contact_for(src)
            ents = rebase_entities(
                msg.entities, data["text_original"], data["text_final"], handle, phone
            )
            caption = data["text_final"]
            posted = []
            for entity in entities:
                if msg.media:
                    buf = io.BytesIO()
                    await self._client.download_media(msg, file=buf)
                    buf.seek(0)
                    sent = await self._client.send_file(
                        entity, buf, caption=caption, caption_entities=ents, parse_mode=None
                    )
                else:
                    sent = await self._client.send_message(
                        entity, caption, entities=ents, parse_mode=None
                    )
                posted.append(int(getattr(sent, "id", 0)) or None)
            result["status"] = "sent"
            result["posted_msg_id"] = posted[0] if posted else None
            self.store.finish(key, "sent", posted_msg_id=result["posted_msg_id"])
            log.info("نُشر %s -> %s", key, result["posted_msg_id"])
        except Exception as exc:  # noqa: BLE001
            log.error("فشل النشر %s: %s\n%s", key, exc, traceback.format_exc())
            result["error"] = ar_error(exc)
            self.store.finish(key, FAILED, error=result["error"])
        result["manual"] = manual
        self.sig_post.emit(result)

    async def _watchdog(self) -> None:
        while not self._stopping:
            await asyncio.sleep(25)
            try:
                if self._client is None:
                    continue
                if not self._client.is_connected():
                    self.sig_state.emit("offline", "انقطع الاتصال، جاري إعادة المحاولة…")
                    try:
                        await self._client.connect()
                    except Exception:
                        continue
                if await self._client.is_user_authorized():
                    self.sig_state.emit("online", "متصل")
                    if self._target_entity is None:
                        await self._resolve_target()
            except Exception:
                continue
