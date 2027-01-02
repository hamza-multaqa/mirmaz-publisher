# -*- coding: utf-8 -*-
"""عميل Bot API صغير (بلا مكتبات خارجية): نداءات، رفع صور، تنزيل ملفات.

التوكن ما ينكتب باللوق أبداً — أي رسالة خطأ تنضّف قبل ما تطلع للواجهة.
"""
from __future__ import annotations

import json
import socket
import ssl
import uuid
from typing import Any, Dict, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from . import proxy as proxymod
from . import relay

API_BASE = "https://api.telegram.org"

# وكيل المستخدم: Cloudflare ترفض Python-urllib (خطأ 1010) فما نوصل الوسيط بدونها.
USER_AGENT = "MultaqaPublisher/1.0"


def clean_base(value: str) -> str:
    """عنوان API: https فقط، وبلا / بالنهاية.

    الفاضي = الوسيط الافتراضي (أو تليكرام الرسمي إذا ماكو وسيط). والعنوان
    الميت (وسيط وقف) ينستبدل بالوسيط الافتراضي بدل ما يوقف البرنامج.
    """
    v = (value or "").strip().rstrip("/")
    if not v:
        return relay.default_base(API_BASE)
    if not v.lower().startswith("https://"):
        return relay.default_base(API_BASE)
    if relay.is_dead(v):
        return relay.default_base(API_BASE)
    return v

ALLOWED_UPDATES = [
    "business_connection",
    "business_message",
    "edited_business_message",
    "deleted_business_messages",
]

# أعطال نت عادية — نعيد المحاولة بصمت
class NetworkError(Exception):
    pass


class TlsError(NetworkError):
    """فشل التحقق من شهادة الاتصال (برنامج حماية يعترض HTTPS)."""


class BotAPIError(Exception):
    def __init__(self, code: int, description: str):
        super().__init__(description)
        self.code = int(code or 0)
        self.description = description or ""

    def __str__(self) -> str:
        return self.description or ("خطأ %d" % self.code)


AR_ERRORS = {
    "Unauthorized": "التوكن غلط. انسخه مرة ثانية من @BotFather.",
    "Not Found": "التوكن غلط أو البوت ما موجود.",
    "Conflict": "البوت مربوط بـwebhook. لازم يتشال حتى يشتغل الجلب.",
    "Forbidden": "البوت ما عنده صلاحية بهذي المحادثة.",
}


def _is_tls(exc: Exception) -> bool:
    """هل السبب شهادة/تشفير، مو انقطاع نت؟"""
    seen = 0
    cur: Any = exc
    while cur is not None and seen < 6:
        if isinstance(cur, ssl.SSLCertVerificationError):
            return True
        text = str(cur).upper()
        if ("CERTIFICATE_VERIFY_FAILED" in text or "SSLCERTVERIFICATIONERROR" in text
                or "SELF-SIGNED CERTIFICATE" in text or "CERTIFICATE CHAIN" in text):
            return True
        cur = getattr(cur, "reason", None) or getattr(cur, "__cause__", None)
        seen += 1
    return False


def _tls_error(reason: Any) -> TlsError:
    return TlsError(str(reason or ""))


def ar_error(exc: Exception, via: str = "") -> str:
    """رسالة عربية مفهومة لأي خطأ يطلع من Bot API."""
    if isinstance(exc, (NetworkError, OSError, TimeoutError)) or _is_tls(exc):
        from .netcheck import explain  # noqa: PLC0415

        return explain(exc, via=via)
    if isinstance(exc, BotAPIError):
        d = (exc.description or "").lower()
        if exc.code == 401 or "unauthorized" in d:
            return AR_ERRORS["Unauthorized"]
        if "chat not found" in d:
            return "القناة مو ملگاية. تأكد من المعرّف (مثل @m_almultaqa) وإن البوت عضو بيها."
        if "not enough rights" in d or "have no rights" in d:
            return "البوت ما عنده صلاحية ينشر بالقناة. خليه أدمن بيها."
        if "bot is not a member" in d:
            return "البوت مو عضو بالقناة. ضيفه أدمن أول."
        if "webhook is active" in d:
            return AR_ERRORS["Conflict"]
        if "message is too long" in d:
            return "النص أطول من المسموح بتليكرام."
        if "wrong file identifier" in d or "file is too big" in d:
            return "الصورة ما تنزل من تليكرام. جرّب منشور ثاني."
        if "chat_write_forbidden" in d or "not enough rights to send" in d:
            return "ما عندك صلاحية نشر بهذي القناة."
        if "business_connection" in d:
            return "الربط بحسابك مو شغّال. راجع خطوة «ربط البوت بحسابك»."
        if "bot_business_missing" in d:
            return "البوت ما مفعّل عليه Secretary Mode. فعّله من @BotFather."
        return exc.description or ("خطأ %d" % exc.code)
    return "%s: %s" % (type(exc).__name__, exc)


class BotAPI:
    """نداءات Bot API. التوكن يبقى داخل هذا الكائن."""

    def __init__(self, token: str, timeout: int = 35,
                 proxy: Optional["proxymod.ProxyConfig"] = None,
                 api_base: str = ""):
        self.token = (token or "").strip()
        self.timeout = timeout
        self.proxy = proxy or proxymod.ProxyConfig()
        self.base = clean_base(api_base)
        self.file_base = self.base + "/file"
        self._opener = proxymod.opener(self.proxy)

    def via(self) -> str:
        return self.proxy.label()

    # -- أساس -------------------------------------------------------------
    def _clean(self, text: str) -> str:
        t = text or ""
        if self.token:
            t = t.replace(self.token, "***")
        return t

    def _url(self, method: str) -> str:
        return "%s/bot%s/%s" % (self.base, self.token, method)

    def _parse(self, raw: bytes) -> Any:
        try:
            payload = json.loads(raw.decode("utf-8", "replace"))
        except Exception:
            raise BotAPIError(0, "رد غير مفهوم من تليكرام.")
        if not isinstance(payload, dict) or not payload.get("ok"):
            if isinstance(payload, dict):
                raise BotAPIError(payload.get("error_code") or 0,
                                  self._clean(payload.get("description") or ""))
            raise BotAPIError(0, "رد غير مفهوم من تليكرام.")
        return payload.get("result")

    def call(self, method: str, params: Optional[Dict[str, Any]] = None,
             timeout: Optional[int] = None,
             files: Optional[Dict[str, Tuple[str, bytes, str]]] = None) -> Any:
        params = params or {}
        headers = {"User-Agent": USER_AGENT}
        if files:
            body, ctype = _multipart(params, files)
            headers["Content-Type"] = ctype
        else:
            body = json.dumps(params, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = Request(self._url(method), data=body, headers=headers)
        try:
            with self._opener.open(req, timeout=timeout or self.timeout) as resp:
                return self._parse(resp.read())
        except HTTPError as exc:
            raw = b""
            try:
                raw = exc.read()
            except Exception:
                pass
            try:
                return self._parse(raw)
            except BotAPIError:
                raise
            except Exception:
                raise BotAPIError(exc.code, self._clean(raw[:200].decode("utf-8", "replace")))
        except (URLError, socket.timeout, TimeoutError) as exc:
            reason = getattr(exc, "reason", exc)
            if _is_tls(exc) or _is_tls(reason):
                raise _tls_error(reason)
            raise NetworkError(self._clean(str(reason)))
        except ssl.SSLError as exc:
            raise _tls_error(exc)
        except OSError as exc:
            if _is_tls(exc):
                raise _tls_error(exc)
            raise NetworkError(self._clean(str(exc)))

    # -- نداءات -----------------------------------------------------------
    def get_me(self) -> Dict[str, Any]:
        return self.call("getMe", timeout=15) or {}

    def get_updates(self, offset: int = 0, timeout: int = 0,
                    allowed=ALLOWED_UPDATES, limit: int = 100):
        return self.call(
            "getUpdates",
            {"offset": int(offset), "timeout": int(timeout), "limit": int(limit),
             "allowed_updates": list(allowed)},
            timeout=int(timeout) + 15,
        ) or []

    def get_chat(self, chat_id) -> Dict[str, Any]:
        return self.call("getChat", {"chat_id": chat_id}, timeout=20) or {}

    def get_chat_member(self, chat_id, user_id) -> Dict[str, Any]:
        return self.call("getChatMember", {"chat_id": chat_id, "user_id": int(user_id)},
                         timeout=20) or {}

    def get_business_connection(self, connection_id: str) -> Dict[str, Any]:
        return self.call("getBusinessConnection",
                         {"business_connection_id": connection_id}, timeout=20) or {}

    def send_message(self, chat_id, text: str, entities=None,
                     business_connection_id: Optional[str] = None,
                     disable_preview: bool = False) -> Dict[str, Any]:
        params: Dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "link_preview_options": {"is_disabled": bool(disable_preview)},
        }
        if entities:
            params["entities"] = entities
        if business_connection_id:
            params["business_connection_id"] = business_connection_id
        return self.call("sendMessage", params, timeout=40) or {}

    def send_photo(self, chat_id, photo: bytes, caption: str = "", entities=None,
                   business_connection_id: Optional[str] = None) -> Dict[str, Any]:
        params: Dict[str, Any] = {"chat_id": chat_id}
        if caption:
            params["caption"] = caption
        if entities:
            params["caption_entities"] = entities
        if business_connection_id:
            params["business_connection_id"] = business_connection_id
        return self.call("sendPhoto", params, timeout=90,
                         files={"photo": ("post.jpg", photo, "image/jpeg")}) or {}

    def get_file(self, file_id: str) -> str:
        res = self.call("getFile", {"file_id": file_id}, timeout=25) or {}
        return res.get("file_path") or ""

    def _file_url(self, file_path: str) -> str:
        return "%s/bot%s/%s" % (self.file_base, self.token, file_path)

    def download(self, file_path: str, max_bytes: int = 20 * 1024 * 1024) -> bytes:
        if not file_path:
            raise BotAPIError(0, "ماكو ملف بهذي الرسالة.")
        url = self._file_url(file_path)
        try:
            with self._opener.open(Request(url, headers={"User-Agent": USER_AGENT}),
                                   timeout=90) as resp:
                data = resp.read(max_bytes + 1)
        except HTTPError as exc:
            raise BotAPIError(exc.code, "ما نزلت الصورة من تليكرام.")
        except (URLError, socket.timeout, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            if _is_tls(exc) or _is_tls(reason):
                raise _tls_error(reason)
            raise NetworkError(self._clean(str(reason)))
        if len(data) > max_bytes:
            raise BotAPIError(0, "الصورة أكبر من 20 ميغا، تليكرام ما يسمح للبوت ينزلها.")
        return data


def _multipart(fields: Dict[str, Any],
               files: Dict[str, Tuple[str, bytes, str]]) -> Tuple[bytes, str]:
    """يبني body بصيغة multipart/form-data بلا مكتبات."""
    boundary = "----Multaqa%s" % uuid.uuid4().hex
    out = bytearray()
    for key, value in fields.items():
        if value is None:
            continue
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        out += b"--" + boundary.encode() + b"\r\n"
        out += ('Content-Disposition: form-data; name="%s"\r\n\r\n' % key).encode("utf-8")
        out += str(value).encode("utf-8") + b"\r\n"
    for key, (filename, data, ctype) in files.items():
        out += b"--" + boundary.encode() + b"\r\n"
        out += ('Content-Disposition: form-data; name="%s"; filename="%s"\r\n'
                % (key, filename)).encode("utf-8")
        out += ("Content-Type: %s\r\n\r\n" % ctype).encode("utf-8")
        out += data + b"\r\n"
    out += b"--" + boundary.encode() + b"--\r\n"
    return bytes(out), "multipart/form-data; boundary=%s" % boundary
