# -*- coding: utf-8 -*-
"""قراءة منشورات مرمزان عبر بوت أعمال (Bot API) بدل Telethon.

الخيط الرئيسي: long polling على getUpdates. النشر والفحص يصيرون بخيوط قصيرة
منفصلة حتى ما يتأخر النشر ورة الـpolling.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import traceback
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import QThread, Signal

from .bot_api import (ALLOWED_UPDATES, BotAPI, BotAPIError, NetworkError, ar_error)
from . import proxy as proxymod
from .netcheck import KIND_TEXT, explain, probe
from .caption import (compose_ex, empty_template_lines, has_contact_hint,
                      rebase_entities)
from .config import Settings, Source
from .paths import app_data_dir
from .store import FAILED, HELD, IGNORED, SENT, Store

log = logging.getLogger("mirmaz.bot")

CAPTION_LIMIT = 1024          # حد تليكرام لكابشن الصورة
POLL_TIMEOUT = 25             # ثواني الانتظار بكل long poll (أقل طلبات = حمل أقل على الوسيط)
CATCHUP_ROUNDS = 10           # جولات الجلب عند الفتح
# منشور وصل والتطبيق مسكّر: ينشر تلقائي إذا عمره أقل من هذا. الأقدم ينتظر ضغطة،
# حتى ما ينزل منشور قديم (أسبوع مثلاً) لحاله أول ما يفتح البرنامج.
CATCHUP_MAX_AGE = 24 * 3600


def _when(ts: Optional[int]) -> str:
    try:
        return datetime.fromtimestamp(int(ts or 0)).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _best_photo(msg: Dict[str, Any]) -> str:
    """أكبر حجم من صورة المنشور."""
    photos = msg.get("photo") or []
    if not isinstance(photos, list) or not photos:
        return ""
    best = max(photos, key=lambda p: int(p.get("file_size") or 0) or int(p.get("width") or 0))
    return str(best.get("file_id") or "")


class BotWorker(QThread):
    sig_state = Signal(str, str)      # connecting / online / offline / catching / error
    sig_error = Signal(str)
    sig_me = Signal(str)              # @username البوت
    sig_channel = Signal(str)         # عنوان القناة
    sig_conn = Signal(str, str)       # ok / off / missing + نص
    sig_item = Signal(dict)           # منشور جديد بالطابور
    sig_post = Signal(dict)           # نتيجة محاولة نشر
    sig_check = Signal(dict)          # نتيجة الفحص
    sig_source = Signal(str)          # اسم المصدر
    sig_unknown = Signal(dict)        # منشور من حساب مو مسجّل كمصدر
    sig_net = Signal(dict)            # نتيجة اختبار مسارات الاتصال

    def __init__(self, settings: Settings, store: Store):
        super().__init__()
        self.settings = settings
        self.store = store
        self._stop = False
        self._api: Optional[BotAPI] = None
        self._polling = False
        self._ready = False
        self._bot_id = 0
        self._api_key = None
        self._conn: Dict[str, Any] = {}

    # ------------------------------------------------------------------
    # خيط الـpolling
    # ------------------------------------------------------------------
    def run(self) -> None:  # noqa: D401
        self._polling = True
        try:
            while not self._stop:
                try:
                    if not self.settings.has_bot():
                        self.sig_state.emit("offline", "ماكو توكن بعد — اكتبه من الإعدادات.")
                        self.msleep(2500)
                        continue
                    self._ensure_api()
                    if not self._ready:
                        if not self._startup():
                            self.msleep(5000)
                            continue
                    self._poll_once()
                    self._publish_due()
                except NetworkError as exc:
                    self.sig_state.emit("offline", self._net_message(exc))
                    self.msleep(6000)
                except BotAPIError as exc:
                    self.sig_state.emit("error", ar_error(exc))
                    self.msleep(6000)
                except Exception as exc:  # noqa: BLE001
                    log.error("حلقة الجلب: %s\n%s", exc, traceback.format_exc())
                    self.sig_state.emit("error", ar_error(exc))
                    self.msleep(4000)
        finally:
            self._polling = False

    def _client(self):
        """عميل Bot API جاهز (نفس اللي بالخيط أو واحد جديد بنفس التوكن والبروكسي)."""
        token = self.settings.bot_token.strip()
        if not token:
            return None
        cfg = self.settings.proxy_config()
        base = self.settings.api_base_clean()
        key = (token, cfg.url, cfg.username, cfg.password, base)
        if (self._api is not None and self._api.token == token
                and getattr(self._api, "proxy", None) == cfg
                and getattr(self._api, "base", base) == base
                and self._api_key in (None, key)):
            return self._api
        self._api = BotAPI(token, proxy=cfg, api_base=base)
        self._api_key = key
        self._ready = False
        return self._api

    def _net_message(self, exc: Exception) -> str:
        """رسالة عطل الشبكة مع تشخيص (هل النت شغّال؟ تليكرام يوصل؟) + تسجيل السبب."""
        try:
            diag = probe(base=self.settings.api_base_clean())
        except Exception:  # noqa: BLE001
            diag = {}
        via = self._api.via() if self._api is not None else ""
        log.error("عطل شبكة (%s): %r | %s", via, exc, diag)
        return explain(exc, diag, via)

    def _ensure_api(self) -> None:
        self._client()

    def _startup(self) -> bool:
        """يتأكد من التوكن والقناة، وبعدها يجيب اللي وصل وانت مسكّر."""
        api = self._api
        if api is None:
            return False
        self.sig_state.emit("connecting", "جاري الاتصال بتليكرام…")
        me = api.get_me()
        self._bot_id = int(me.get("id") or 0)
        username = "@" + (me.get("username") or "")
        if username != self.settings.bot_username:
            self.settings.bot_username = username
            self.settings.save()
        self.sig_me.emit(username)
        self._check_channel(quiet=True)
        self._emit_sources()
        self._ready = True
        self.sig_state.emit("online", "متصل — ناطر منشورات مرمزان.")
        self._catch_up()
        self.rearm_backlog()
        self._publish_due()
        return True

    def _catch_up(self) -> None:
        """يقرأ كل الـupdates المعلّقة (تليكرام يحتفظ بيها 24 ساعة)."""
        api = self._api
        if api is None:
            return
        self.sig_state.emit("catching", "جاري جلب اللي وصل وانت مسكّر…")
        found = 0
        for _ in range(CATCHUP_ROUNDS):
            if self._stop:
                break
            offset = int(self.store.kv_get("last_update_id", "0") or 0) + 1
            try:
                updates = api.get_updates(offset=offset, timeout=0)
            except NetworkError:
                raise
            except BotAPIError as exc:
                log.warning("جلب عند الفتح: %s", exc)
                break
            if not updates:
                break
            for upd in updates:
                if self._handle(upd, catchup=True):
                    found += 1
        if found:
            log.info("جلب عند الفتح: %d منشور جديد", found)
            self.sig_state.emit("online", "متصل — وصل %d منشور وانت مسكّر." % found)
        else:
            self.sig_state.emit("online", "متصل — ناطر منشورات مرمزان.")

    def _poll_once(self) -> None:
        api = self._api
        if api is None:
            return
        offset = int(self.store.kv_get("last_update_id", "0") or 0) + 1
        updates = api.get_updates(offset=offset, timeout=POLL_TIMEOUT)
        for upd in updates:
            self._handle(upd, catchup=False)

    def stop(self) -> None:  # noqa: D401
        self._stop = True

    # ------------------------------------------------------------------
    # معالجة الـupdates
    # ------------------------------------------------------------------
    def _handle(self, upd: Dict[str, Any], catchup: bool = False) -> bool:
        uid = int(upd.get("update_id") or 0)
        added = False
        try:
            if "business_connection" in upd:
                self._on_connection(upd["business_connection"] or {})
            elif "business_message" in upd:
                added = self._on_message(upd["business_message"] or {}, uid, catchup)
            elif "edited_business_message" in upd:
                self._on_edit(upd["edited_business_message"] or {})
            elif "deleted_business_messages" in upd:
                self._on_deleted(upd["deleted_business_messages"] or {})
        except Exception as exc:  # noqa: BLE001
            log.error("update فشل %s: %s\n%s", uid, exc, traceback.format_exc())
            self.sig_error.emit(ar_error(exc))
        finally:
            if uid:
                self.store.kv_set("last_update_id", uid)
        return added

    def _on_connection(self, conn: Dict[str, Any]) -> None:
        cid = str(conn.get("id") or "")
        enabled = bool(conn.get("is_enabled"))
        self._conn = conn
        changed = (
            cid != self.settings.business_connection_id
            or enabled != self.settings.connection_enabled
            or int(conn.get("user_chat_id") or 0) != int(self.settings.user_chat_id or 0)
        )
        self.settings.business_connection_id = cid
        self.settings.connection_enabled = enabled
        self.settings.user_chat_id = int(conn.get("user_chat_id") or 0)
        if changed:
            self.settings.save()
        log.info("ربط بوت الأعمال: %s (مفعّل=%s)", cid, enabled)
        self.sig_conn.emit(
            "ok" if enabled else "off",
            "البوت مربوط بحسابك ✓" if enabled else "الربط موقّف من تليكرام.",
        )

    def _is_source(self, chat: Dict[str, Any]) -> Optional[Source]:
        keys = self.settings.source_keys()
        if not keys:
            return Source(key=str(chat.get("id") or ""), label=chat.get("title") or "")
        username = str(chat.get("username") or "").lower()
        cid = str(chat.get("id") or "")
        for src in self.settings.enabled_sources():
            key = src.key.strip().lstrip("@").lower()
            if username and username == key:
                return src
            if cid and cid == key:
                return src
        return None

    def _on_message(self, msg: Dict[str, Any], uid: int, catchup: bool) -> bool:
        chat = msg.get("chat") or {}
        chat_id0 = int(chat.get("id") or 0)
        username0 = str(chat.get("username") or "")
        name0 = (" ".join(x for x in [chat.get("first_name"), chat.get("last_name")] if x)
                 or chat.get("title") or "")
        # كل محادثة نشوفها منها منشور تنكتب، حتى المصادر اللي ما مسجّلة بعد
        self.store.remember_chat(chat_id0, username0, name0, _when(msg.get("date")))
        src = self._is_source(chat)
        if src is None:
            log.info("منشور من حساب مو مسجّل كمصدر: id=%s @%s %s", chat_id0, username0, name0)
            self.sig_unknown.emit({"chat_id": chat_id0, "username": username0,
                                   "name": name0, "when": _when(msg.get("date"))})
            return False
        text = (msg.get("caption") or msg.get("text") or "").strip()
        photo_id = _best_photo(msg)
        if not text and not photo_id:
            return False
        chat_id = int(chat.get("id") or 0)
        msg_id = int(msg.get("message_id") or 0)
        key = "%s:%s" % (chat_id, msg_id)
        if self.store.is_known(key) or self.store.has_update(uid):
            log.info("تكرار متجاهَل %s", key)
            return False
        handle, phone = self.settings.contact_for(src)
        final, how, block_used = compose_ex(text, handle, phone, src.block, src.append_block)
        ents = msg.get("caption_entities") or msg.get("entities") or []
        # بلوك فاضي (سطر «تلگرام :» بلا معرّف): يتوقف للنظر
        blank = empty_template_lines(final)
        needs_review = bool(blank)
        if blank:
            log.warning("بلوك التعريف فاضي (%s): %s", key, " | ".join(blank))
        elif how == "untouched":
            if has_contact_hint(final):
                # بيه أثر معلومات تواصل وما عرفنا نعبّيه — الأمان أولاً: تدقيق
                needs_review = True
                log.warning("منشور بيه معلومات تواصل ما انعرفت (%s) — ناطي تدقيق", key)
            else:
                # ماكو شي ينعبّى وماكو شي ينضاف: المنشور جاهز مثل ما هو
                log.info("منشور بلا حاجة لتعبئة (%s) — ينشر مثل ما وصل", key)
        # منشور وصل والتطبيق مسكّر: ينشر تلقائي إذا لسه طازج (آخر ٢٤ ساعة)
        stamp = int(msg.get("date") or 0)
        age = (int(time.time()) - stamp) if stamp else None
        fresh_backlog = bool(catchup) and age is not None and 0 <= age <= CATCHUP_MAX_AGE
        text_only_ok = bool(photo_id) or bool(getattr(self.settings, "text_only_auto", True))
        auto = ((not catchup or fresh_backlog) and bool(self.settings.auto_publish)
                and text_only_ok and not needs_review)
        if catchup and fresh_backlog:
            log.info("منشور من الجلب عمره %d دقيقة — مؤهّل للنشر التلقائي", age // 60)
        # التأخير = حد أدنى قبل النشر. الفاصل بين المنشورات وحد المصدر يتحدّدون
        # بالطابور (_plan_queue) لأنهم يعتمدون على اللي اننشر قبله.
        delay = self.settings.delay_minutes() if auto else 0
        floor = int(time.time()) + delay * 60 if delay else 0
        added = self.store.add(
            key, chat_id, msg_id, text, final,
            status=HELD, auto=auto,
            source_key=src.key, source_label=src.display(),
            arrived_at=_when(msg.get("date")),
            update_id=uid, file_id=photo_id,
            entities=json.dumps(ents, ensure_ascii=False) if ents else "",
            composed=(how == "append"),
            block_used=block_used,
            needs_review=needs_review,
        )
        if not added:
            return False
        if floor:
            self.store.set_due(key, floor)
            self.store.set_hold(key, floor)
            log.info("منشور مؤجّل %s — ما ينشر قبل %d دقيقة", key, delay)
        if photo_id:
            self._fetch_photo(key, photo_id)
        row_now = self.store.get(key) or {}
        data = {
            "key": key,
            "msg_id": msg_id,
            "chat_id": chat_id,
            "text_original": text,
            "text_final": final,
            "has_media": bool(photo_id),
            "source_key": src.key,
            "source_label": src.display(),
            "media_path": (self.store.get(key) or {}).get("media_path") or "",
            "date": _when(msg.get("date")),
            "catchup": bool(catchup),
            "composed": how == "append",
            "how": how,
            "needs_review": needs_review,
            "due_at": int(row_now.get("due_at") or 0),
            "wait_reason": row_now.get("wait_reason") or "",
        }
        log.info("وصل منشور %s (جلب=%s مؤهّل للنشر التلقائي=%s)", key, catchup, auto)
        self.sig_item.emit(data)
        if auto:
            # نفس الخيط: نرتّب الطابور، وإذا صار دوره هلّق ينشر
            self._publish_due()
        return True

    def _on_edit(self, msg: Dict[str, Any]) -> None:
        chat = msg.get("chat") or {}
        if self._is_source(chat) is None:
            return
        key = "%s:%s" % (int(chat.get("id") or 0), int(msg.get("message_id") or 0))
        row = self.store.get(key)
        if not row:
            return
        if row.get("status") != HELD or int(row.get("edited") or 0):
            return                      # منشور أو عدّله هو بنفسه — ما نلمسه
        text = (msg.get("caption") or msg.get("text") or "").strip()
        if not text:
            return
        src = self._is_source(chat)
        handle, phone = self.settings.contact_for(src)
        final, how, block_used = compose_ex(text, handle, phone, src.block, src.append_block)
        self.store.replace_from_source(key, text, final, block_used, how == "untouched")
        self.store.set_composed(key, how == "append")
        self.sig_item.emit({"key": key, "edited_source": True})

    def _on_deleted(self, payload: Dict[str, Any]) -> None:
        chat = payload.get("chat") or {}
        if self._is_source(chat) is None:
            return
        chat_id = int(chat.get("id") or 0)
        for msg_id in payload.get("message_ids") or []:
            key = "%s:%s" % (chat_id, int(msg_id))
            row = self.store.get(key)
            if row and row.get("status") == HELD:
                self.store.set_status(key, IGNORED, "انمسح من مرمزان قبل النشر.")
                log.info("منشور انمسح من المصدر: %s", key)

    # ------------------------------------------------------------------
    # الصور
    # ------------------------------------------------------------------
    def _media_dir(self):
        d = app_data_dir() / "media"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _fetch_photo(self, key: str, file_id: str) -> Optional[str]:
        api = self._api
        if api is None or not file_id:
            return None
        row = self.store.get(key) or {}
        target = self._media_dir() / ("%s.jpg" % key.replace(":", "_"))
        try:
            path = api.get_file(file_id)
            data = api.download(path)
            target.write_bytes(data)
            self.store.set_media(key, str(target))
            return str(target)
        except Exception as exc:  # noqa: BLE001
            log.warning("تعذّر تنزيل صورة %s: %s", key, exc)
            return None

    def _photo_bytes(self, row: Dict[str, Any]) -> Optional[bytes]:
        path = row.get("media_path") or ""
        if path:
            try:
                with open(path, "rb") as fh:
                    return fh.read()
            except Exception:
                pass
        file_id = row.get("file_id") or ""
        if file_id:
            got = self._fetch_photo(row["key"], file_id)
            if got:
                try:
                    with open(got, "rb") as fh:
                        return fh.read()
                except Exception:
                    return None
        return None

    # ------------------------------------------------------------------
    # النشر المؤجّل
    # ------------------------------------------------------------------
    def _source(self, key: str) -> Optional[Source]:
        """حساب المصدر من مفتاحه."""
        want = (key or "").strip()
        for src in self.settings.sources:
            if (src.key or "").strip() == want:
                return src
        return None

    @staticmethod
    def _period_start(src: Source) -> str:
        """بداية المدة اللي ينحسب بيها حد المصدر (اليوم أو الشهر)."""
        now = datetime.now()
        if src.period() == "month":
            return now.strftime("%Y-%m-01 00:00:00")
        return now.strftime("%Y-%m-%d 00:00:00")

    def _plan_queue(self) -> None:
        """يرتّب طابور الانتظار: فاصل بين المنشورات + حد لكل مصدر.

        يشتغل كل جولة جلب وبعد كل نشر وعند الفتح، ووقت آخر نشر محفوظ بالسجل —
        فالفاصل وحد المصدر يكمّلون بعد إغلاق التطبيق وإعادة فتحه.
        """
        s = self.settings
        if not s.auto_publish:
            return
        try:
            rows = self.store.schedulable()
        except Exception as exc:  # noqa: BLE001
            log.warning("ترتيب الطابور: %s", exc)
            return
        if not rows:
            return
        now = int(time.time())
        interval = s.interval_minutes() * 60
        next_ok = now
        if interval:
            last = self.store.last_publish_ts()
            if last:
                next_ok = max(now, last + interval)
        counts: Dict[str, int] = {}
        for row in rows:
            src_key = row.get("source_key") or ""
            src = self._source(src_key)
            reason = ""
            if src is not None and src.limit():
                if src_key not in counts:
                    counts[src_key] = self.store.count_published(
                        src_key, self._period_start(src))
                if counts[src_key] >= src.limit():
                    reason = "وصل حد المصدر (%s) — ينشر %s" % (
                        src.limit_label(),
                        "بكرة" if src.period() == "day" else "الشهر الجاي")
                else:
                    counts[src_key] += 1
            if reason:
                if row.get("due_at") is not None:
                    self.store.clear_due(row["key"])
                if (row.get("wait_reason") or "") != reason:
                    self.store.set_wait_reason(row["key"], reason)
                continue
            # الوقت ينحسب من الصفر كل جولة: لو المستخدم طفّى الفاصل أو غيّره،
            # المنشور يرجع لوقته الجديد بدل ما يبقى معلّق على وقت محسوب قبل.
            # أرضية التأخير ثابتة ومحفوظة وقت الوصول؛ الفاصل ينحسب من جديد كل جولة
            slot = max(next_ok, now, int(row.get("hold_until") or 0))
            next_ok = slot + interval
            if int(row.get("due_at") or 0) != slot:
                self.store.set_due(row["key"], slot)
            if row.get("wait_reason"):
                self.store.set_wait_reason(row["key"], "")

    def _publish_due(self) -> None:
        """ينشر المنشور اللي صار دوره (فاصل المنشورات + حد المصدر + التأخير)."""
        if not self.settings.auto_publish:
            return
        for _ in range(6):
            self._plan_queue()
            try:
                rows = self.store.due(int(time.time()))
            except Exception as exc:  # noqa: BLE001
                log.warning("فحص المؤجّلة: %s", exc)
                return
            if not rows:
                return
            key = rows[0]["key"]
            self.store.clear_due(key)
            log.info("دور المنشور جاء — نشر %s", key)
            self._publish(key, manual=False)
            if (self.store.get(key) or {}).get("status") != SENT:
                return      # فشل النشر: ما نكمل على اللي بعده

    # ------------------------------------------------------------------
    # إعادة بناء بلوك التعريف للمنشورات المنتظرة
    # ------------------------------------------------------------------
    def rebuild_pending(self) -> int:
        """يعيد بناء نص المنشورات اللي لسه بالانتظار بعد أي إصلاح بالتعبئة.

        النص ينبنى وقت الوصول وينحفظ بالسجل، فالمنشورات القديمة تحمل نص النسخة
        القديمة. هذي الدالة تعيد بناءها من النص الأصلي بنفس قواعد اليوم — بلا ما
        تلمس منشور عدّله هو بيده.
        """
        fixed = 0
        try:
            rows = self.store.pending_for_rebuild()
        except Exception as exc:  # noqa: BLE001
            log.warning("إعادة بناء المنتظرة: %s", exc)
            return 0
        for row in rows:
            key = row.get("key") or ""
            original = row.get("text_original") or ""
            if not key or not original:
                continue
            src = self._source(row.get("source_key") or "")
            handle, phone = self.settings.contact_for(src)
            block = src.block if src is not None else ""
            append_block = src.append_block if src is not None else True
            final, how, block_used = compose_ex(original, handle, phone, block, append_block)
            blank = empty_template_lines(final)
            if final != row.get("text_final"):
                self.store.replace_from_source(
                    key, original, final, block_used, needs_review=bool(blank),
                )
                self.store.set_composed(key, how == "append")
                self.store.set_status(key, HELD, error=None)
                self.store.set_wait_reason(key, "")
                fixed += 1
            else:
                # النص نفسه بس الأعلام يمكن خربانة (1.4.1 كان يعلّم منشورات سليمة
                # «ناطي تدقيق»، والمنشور يبقى واقف للأبد). نصلّحها كل فتحة.
                self.store.set_needs_review(key, bool(blank))
                self.store.set_composed(key, how == "append")
        if fixed:
            log.info("انعاد بناء بلوك التعريف لـ%d منشور منتظر", fixed)
        return fixed

    def rearm_backlog(self) -> int:
        """منشورات وصلت والتطبيق مسكّر (auto=0) — نرجّعها للطابور إذا لسه طازجة.

        كان المنشور اللي يوصل بالجلب يبقى ميت بالطابور إلى أن ينضغط «أرسل» بيد.
        صار ينشر تلقائي إذا عمره أقل من CATCHUP_MAX_AGE، ويبقى محترم للفاصل وحد المصدر.
        """
        cutoff = _when(int(time.time()) - CATCHUP_MAX_AGE)
        try:
            n = self.store.rearm_pending(
                cutoff, need_photo=not bool(getattr(self.settings, "text_only_auto", True)))
        except Exception as exc:  # noqa: BLE001
            log.warning("إرجاع منشورات الجلب للطابور: %s", exc)
            return 0
        if n:
            log.info("انرجّع %d منشور من الجلب للطابور التلقائي", n)
        return n

    # ------------------------------------------------------------------
    # النشر
    # ------------------------------------------------------------------
    def replan(self) -> None:
        """بعد تغيير الإعدادات (فاصل/حد/تلقائي): رتّب الطابور من جديد وانشر اللي صار دوره."""
        threading.Thread(target=self._publish_due, daemon=True).start()

    def publish(self, key: str, manual: bool = True) -> None:
        threading.Thread(target=self._publish, args=(key, manual), daemon=True).start()

    def _destination(self) -> Tuple[Any, str]:
        s = self.settings
        if s.send_to_me:
            if not s.user_chat_id:
                raise BotAPIError(0, "البوت لسه ما مربوط بحسابك — راجع خطوة الربط.")
            return int(s.user_chat_id), "أرسلها إليّ"
        channel = s.channel_clean()
        if not channel:
            raise BotAPIError(0, "ما مختارة قناة. اكتب معرّف القناة بالإعدادات.")
        return channel, (s.target_label() or channel)

    def _publish(self, key: str, manual: bool = True) -> None:
        result = {"key": key, "status": FAILED, "error": None, "posted_msg_id": None,
                  "manual": manual}
        api = self._client()
        if api is None:
            result["error"] = "ماكو توكن. اكتبه من الإعدادات أول."
            self.store.finish(key, FAILED, error=result["error"])
            self.sig_post.emit(result)
            return
        row = self.store.get(key)
        if not row:
            result["error"] = "المنشور مو موجود بالسجل."
            self.sig_post.emit(result)
            return
        blank = empty_template_lines(row.get("text_final") or "")
        if blank:
            result["error"] = (
                "ما اننشر: بلوك التعريف فاضي — «%s» بلا معرّف ولا رقم. "
                "صحّح «بيانات المكتبة» بالإعدادات أو بلوك المصدر، وبعدين أرسله."
                % blank[0]
            )
            self.store.set_status(key, HELD, error=result["error"])
            self.store.set_wait_reason(key, "بلوك التعريف فاضي — يحتاج تصحيح")
            self.sig_post.emit(result)
            return
        self.store.mark_sending(key)
        try:
            chat_id, label = self._destination()
            text = row.get("text_final") or ""
            src = next((s for s in self.settings.sources if s.key == row.get("source_key")), None)
            handle, phone = self.settings.contact_for(src)
            raw_ents = []
            if row.get("entities"):
                try:
                    raw_ents = json.loads(row["entities"])
                except Exception:
                    raw_ents = []
            ents = rebase_entities(raw_ents, row.get("text_original") or "", text, handle,
                                   phone, row.get("block_used") or "")
            photo = self._photo_bytes(row)
            if photo and len(text) <= CAPTION_LIMIT:
                res = api.send_photo(chat_id, photo, text, ents)
            elif photo:
                res = api.send_photo(chat_id, photo)
                extra = api.send_message(chat_id, text, ents)
                res = extra or res
            else:
                res = api.send_message(chat_id, text, ents)
            posted = int(res.get("message_id") or 0) or None
            result["status"] = SENT
            result["posted_msg_id"] = posted
            result["destination"] = label
            self.store.finish(key, SENT, posted_msg_id=posted)
            log.info("نُشر %s -> %s (%s)", key, posted, label)
        except Exception as exc:  # noqa: BLE001
            result["error"] = ar_error(exc, via=self._api.via() if self._api else "")
            log.error("فشل النشر %s: %s", key, exc)
            self.store.finish(key, FAILED, error=result["error"])
        self.sig_post.emit(result)

    # ------------------------------------------------------------------
    # الفحص (شاشة «شنو ناقص»)
    # ------------------------------------------------------------------
    def check(self) -> None:
        threading.Thread(target=self._check, daemon=True).start()

    def test_connection(self) -> None:
        """يجرّب كل مسارات الاتصال (اليدوي/بروكسي ويندوز/مباشر) ويقول شنو نجح."""
        threading.Thread(target=self._test_connection, daemon=True).start()

    def _test_connection(self) -> None:
        s = self.settings
        manual = proxymod.parse(s.proxy_url, s.proxy_user, s.proxy_pass)
        cands = proxymod.candidates(s.proxy_mode, manual)
        pac = proxymod.pac_url()
        rows = []
        base = s.api_base_clean()
        for cfg in cands:
            ok, kind, detail = proxymod.probe(cfg, url=base)
            if ok:
                text = "نجح ✓"
            else:
                text = "فشل — " + KIND_TEXT.get(kind, KIND_TEXT["other"])
            rows.append({"label": cfg.label(), "ok": ok, "kind": kind, "text": text})
            log.info("اختبار اتصال (%s): %s %s", cfg.label(), ok, kind)
        best = next((r for r in rows if r["ok"]), None)
        out = {
            "rows": rows,
            "base": base,
            "ok": bool(best),
            "best": best["label"] if best else "",
            "pac": pac,
            "mode": s.proxy_mode,
        }
        self.sig_net.emit(out)

    def _check_channel(self, quiet: bool = False) -> Dict[str, Any]:
        s = self.settings
        api = self._client()
        if api is None:
            return {"ok": False, "state": "missing", "text": "ماكو توكن بعد."}
        channel = s.channel_clean()
        if not channel:
            return {"ok": False, "state": "missing", "text": "ما مكتوب معرّف القناة."}
        try:
            chat = api.get_chat(channel)
        except BotAPIError as exc:
            return {"ok": False, "state": "err", "text": ar_error(exc)}
        title = chat.get("title") or chat.get("username") or channel
        if chat.get("username"):
            title = "%s (@%s)" % (title, chat.get("username"))
        s.target_title = chat.get("title") or s.target_title
        s.save()
        if not quiet:
            self.sig_channel.emit(title)
        try:
            member = api.get_chat_member(channel, self._bot_id or 0)
        except BotAPIError as exc:
            return {"ok": False, "state": "err",
                    "text": "البوت مو عضو بالقناة. ضيفه أدمن أول. (%s)" % ar_error(exc)}
        status = str(member.get("status") or "")
        can_post = member.get("can_post_messages")
        if status not in ("administrator", "creator"):
            return {"ok": False, "state": "err",
                    "text": "البوت موجود بالقناة بس مو أدمن — خليه أدمن حتى ينشر."}
        if status == "administrator" and can_post is False:
            return {"ok": False, "state": "err",
                    "text": "البوت أدمن بس صلاحية «نشر المنشورات» مطفأة. فعّلها."}
        return {"ok": True, "state": "ok", "text": "البوت يقدر ينشر بالقناة ✓", "title": title}

    def _connection_state(self) -> Dict[str, Any]:
        s = self.settings
        api = self._client()
        if api is None:
            return {"ok": False, "state": "missing", "text": "ماكو توكن بعد."}
        if s.business_connection_id:
            try:
                conn = api.get_business_connection(s.business_connection_id)
            except BotAPIError as exc:
                return {"ok": False, "state": "err", "text": ar_error(exc)}
            enabled = bool(conn.get("is_enabled"))
            s.connection_enabled = enabled
            s.user_chat_id = int(conn.get("user_chat_id") or s.user_chat_id or 0)
            s.save()
            if enabled:
                return {"ok": True, "state": "ok", "text": "البوت مربوط بحسابك ✓"}
            return {"ok": False, "state": "off",
                    "text": "الربط موجود بس موقّف — شغّله من تليكرام."}
        # ماكو ربط محفوظ: إذا الجلب واقف نفحص مرة وحدة بأنفسنا
        if not self._polling:
            try:
                offset = int(self.store.kv_get("last_update_id", "0") or 0) + 1
                for upd in api.get_updates(offset=offset, timeout=0):
                    uid = int(upd.get("update_id") or 0)
                    if "business_connection" in upd:
                        self._on_connection(upd["business_connection"] or {})
                    if uid:
                        self.store.kv_set("last_update_id", uid)
                if s.business_connection_id:
                    return self._connection_state()
            except Exception:
                pass
        return {"ok": False, "state": "missing",
                "text": "البوت لسه مو مربوط بحسابك — راجع خطوة الربط بتليكرام."}

    def _check(self) -> None:
        out: Dict[str, Any] = {}
        api = self._client()
        if api is None:
            out["token"] = {"ok": False, "state": "missing", "text": "ماكو توكن بعد."}
        else:
            me = None
            try:
                me = api.get_me()
            except NetworkError as exc:
                log.warning("فحص التوكن: عطل شبكة (%r) — نعيد المحاولة مرة وحدة", exc)
                try:
                    import time as _t

                    _t.sleep(2)
                    me = api.get_me()
                except Exception as exc2:  # noqa: BLE001
                    out["token"] = {"ok": False, "state": "err",
                                    "text": self._net_message(exc2)}
            except Exception as exc:  # noqa: BLE001
                out["token"] = {"ok": False, "state": "err", "text": ar_error(exc)}
            if me is not None:
                self._bot_id = int(me.get("id") or 0)
                out["token"] = {
                    "ok": True, "state": "ok",
                    "text": "التوكن شغّال ✓ — البوت @%s" % (me.get("username") or ""),
                }
                self.sig_me.emit("@" + (me.get("username") or ""))
        out["connection"] = self._connection_state()
        try:
            out["channel"] = self._check_channel()
            if out["channel"].get("title"):
                self.sig_channel.emit(out["channel"]["title"])
        except Exception as exc:  # noqa: BLE001
            out["channel"] = {"ok": False, "state": "err", "text": ar_error(exc)}
        self.sig_check.emit(out)

    # ------------------------------------------------------------------
    def _emit_sources(self) -> None:
        names = [s.display() for s in self.settings.enabled_sources()]
        self.sig_source.emit("، ".join(names) if names else "ماكو مصدر محدد")

    def refresh(self) -> None:
        """بعد ما تتغيّر الإعدادات: يعيد الفحص من جديد."""
        self._ready = False
