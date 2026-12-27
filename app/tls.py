# -*- coding: utf-8 -*-
"""شهادات TLS: نتحقق من خلال مخزن شهادات ويندوز.

برامج الحماية (Kaspersky وأمثالها) تفتح اتصال HTTPS وتعيد توقيعه بشهادتها.
بايثون يتحقق من قائمة شهادات جوّاه، فيرفض شهادة الحماية ويطلع الخطأ كأنه
«ماكو إنترنت». truststore يخلّي التحقق يصير على مخزن ويندوز نفسه، فيقبل شهادة
الحماية — والتحقق يبقى شغّال، ماكو تعطيل.
"""
from __future__ import annotations

import logging

log = logging.getLogger("mirmaz.tls")

_enabled = False
_tried = False


def enable_system_trust() -> bool:
    """يخلّي ssl يتحقق من مخزن شهادات النظام. يرجع True إذا نجح."""
    global _enabled, _tried
    if _enabled:
        return True
    if _tried:
        return False
    _tried = True
    try:
        import truststore  # noqa: PLC0415

        truststore.inject_into_ssl()
        _enabled = True
        log.info("TLS: التحقق صار على مخزن شهادات ويندوز (truststore)")
    except Exception as exc:  # noqa: BLE001
        log.info("TLS: truststore مو متاح (%s) — نستعمل شهادات بايثون", exc)
    return _enabled


def is_enabled() -> bool:
    return _enabled
