# -*- coding: utf-8 -*-
"""تشخيص أخطاء الشبكة: شنو صار بالضبط، وشنو السبب المرجّح.

الهدف: ما نطلع للمستخدم رسالة عامة «ماكو إنترنت» وهي غلط — نفرّق بين:
شهادة مرفوضة، DNS، وقت انتهى، اتصال انرفض، ماكو طريق، أو شي ثاني.
"""
from __future__ import annotations

import errno
import logging
import socket
import ssl
import time
from typing import Any, Dict, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

log = logging.getLogger("mirmaz.net")

KIND_TEXT = {
    "tls": ("ما نگدر نتحقق من شهادة تليكرام — برنامج حماية (Kaspersky أو مثله) يعترض "
            "الاتصال. أضف البرنامج للاستثناءات أو طفّي «فحص HTTPS»، وجرّب مرة ثانية."),
    "dns": "ما عرفنا نلگى عنوان تليكرام (DNS). جرّب تغيّر DNS أو تعيد تشغيل الراوتر.",
    "timeout": "تليكرام ما رد بالوقت المحدد — النت بطيء أو الاتصال محجوب.",
    "refused": ("الاتصال انرفض. غالباً جدار حماية ويندوز أو Smart App Control يمنع "
                "البرنامج (لأنه غير موقّع) — اسمح له بالخروج."),
    "unreachable": "ماكو طريق للشبكة. تأكد من الواي فاي أو الكيبل.",
    "proxy_auth": "البروكسي يطلب اسم مستخدم وكلمة سر — اكتبهن بالإعدادات.",
    "other": "ما وصلنا لتليكرام. تأكد من النت وجرّب مرة ثانية.",
}


def _walk(exc: Exception):
    cur: Any = exc
    for _ in range(6):
        if cur is None:
            return
        yield cur
        cur = getattr(cur, "reason", None) or getattr(cur, "__cause__", None)


def classify(exc: Exception) -> str:
    """نوع العطل: tls / dns / timeout / refused / unreachable / other."""
    for cur in _walk(exc):
        if isinstance(cur, ssl.SSLCertVerificationError):
            return "tls"
        text = str(cur).upper()
        if ("CERTIFICATE_VERIFY_FAILED" in text or "SSLCERTVERIFICATIONERROR" in text
                or "SELF-SIGNED CERTIFICATE" in text or "CERTIFICATE CHAIN" in text
                or "UNKNOWN CA" in text):
            return "tls"
    for cur in _walk(exc):
        if isinstance(cur, socket.gaierror):
            return "dns"
        if isinstance(cur, (socket.timeout, TimeoutError)):
            return "timeout"
        if isinstance(cur, (ConnectionRefusedError, ConnectionResetError, ConnectionAbortedError)):
            return "refused"
        if isinstance(cur, OSError):
            err = getattr(cur, "errno", None)
            if err in (errno.ENETUNREACH, errno.EHOSTUNREACH):
                return "unreachable"
            if err == errno.ECONNREFUSED:
                return "refused"
            if err == errno.ETIMEDOUT:
                return "timeout"
        low = str(cur).lower()
        if ("name or service not known" in low or "getaddrinfo failed" in low
                or "nodename nor servname" in low or "temporary failure in name resolution" in low
                or "no address associated with hostname" in low):
            return "dns"
        if "timed out" in low or "timeout" in low:
            return "timeout"
        if ("connection refused" in low or "connection reset" in low
                or "forcibly closed" in low or "10061" in low):
            return "refused"
        if "network is unreachable" in low or "no route to host" in low:
            return "unreachable"
    return "other"


def explain(exc: Exception, diag: Optional[Dict[str, str]] = None, via: str = "") -> str:
    """رسالة عربية واحدة تسمّي السبب، والمسار اللي فشل، وخلاصة الفحص إن وجدت."""
    kind = classify(exc)
    base = KIND_TEXT.get(kind, KIND_TEXT["other"])
    if via:
        base = "(%s) %s" % (via, base)
    if not diag:
        return base
    tg, gen = diag.get("telegram"), diag.get("general")
    if tg == "ok" and gen == "ok":
        return base + "  (النت شغّال هسة — جرّب مرة ثانية، يمكن كانت لحظة انقطاع.)"
    if tg != "ok" and gen == "ok":
        return base + ("  (النت على هذا الجهاز شغّال، بس الاتصال بتليكرام مسدود — "
                       "جدار حماية أو برنامج حماية يمنع البرنامج.)")
    if gen and gen != "ok":
        return base + "  (النت نفسه مو واصل على هذا الجهاز.)"
    return base


_cache: Dict[str, Any] = {"at": 0.0, "data": {}}
PROBES = (("telegram", "https://api.telegram.org"),
          ("general", "https://www.microsoft.com"))


def _probe_url(url: str, timeout: int) -> str:
    try:
        req = Request(url, headers={"User-Agent": "MultaqaPublisher"})
        with urlopen(req, timeout=timeout) as resp:
            resp.read(64)
        return "ok"
    except HTTPError:
        return "ok"          # وصل للسيرفر، بس رد HTTP
    except Exception as exc:  # noqa: BLE001
        return classify(exc)


def probe(timeout: int = 6, force: bool = False, base: str = "") -> Dict[str, str]:
    """يفحص: تليكرام (أو عنوان الـAPI) يوصل؟ والنت عموماً يوصل؟ (محفوظة 30 ثانية)"""
    now = time.time()
    if not force and _cache["data"] and now - _cache["at"] < 30:
        return _cache["data"]
    probes = list(PROBES)
    if base:
        probes[0] = ("telegram", base)
    data = {name: _probe_url(url, timeout) for name, url in probes}
    _cache.update(at=now, data=data)
    log.info("فحص الشبكة: %s", data)
    return data
