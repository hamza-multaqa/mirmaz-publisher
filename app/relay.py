# -*- coding: utf-8 -*-
"""عنوان البروكسي اللي يوصّل البرنامج بتليكرام من العراق.

تليكرام محجوب مباشرة من العراق، فالبرنامج يكلّم وسيط HTTPS يمرّر الطلبات إلى
api.telegram.org. الوسيط الأول كان على Netlify، ووقف لأن الخطة المجانية تحسب
**مدة التشغيل**: long poll كل ٥ ثواني = ٢٤ ساعة تشغيل باليوم = ٧٢٠ ساعة بالشهر،
والحد ١٠٠ ساعة. أي وسيط على Netlify يموت بنفس المدة.

هسه الوسيط على Cloudflare Workers (مجاني: ١٠٠ ألف طلب باليوم، وما يحسب وقت
الانتظار). العنوان ينكتب هنا وينزل جوا النسخة، فما يحتاج المستخدم يكتب شي.
"""
from __future__ import annotations

# عنوان الوسيط الجديد (فاضي = نكلّم تليكرام مباشرة).
RELAY_BASE = "https://multaqa-relay.hamza94wee.workers.dev/9e1f82830e24df879b49163f349db9e9e9c9dad8"

# عناوين ميتة: أي إعداد قديم يشير لها ينستبدل بالعنوان الجديد تلقائياً.
DEAD_BASES = ("multaqa-proxy.netlify.app",)


def is_dead(base: str) -> bool:
    """هل العنوان المحفوظ يشير لوسيط وقف؟"""
    text = (base or "").strip().lower()
    if not text:
        return False
    for host in DEAD_BASES:
        if host in text:
            return True
    return False


def default_base(official: str) -> str:
    """العنوان الافتراضي: الوسيط إذا موجود، وإلا تليكرام الرسمي."""
    return RELAY_BASE or official
