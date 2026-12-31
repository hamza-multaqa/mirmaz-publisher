# -*- coding: utf-8 -*-
"""ليش المنشور واقف — سطر واحد يشرح سبب انتظار المنشور.

البرنامج لازم يشرح نفسه: المستخدم ما لازم يفتح لوق ولا يخمّن. كل منشور منتظر
تطلع على بطاقته جملة وحدة تقول شنو يمنعه من النشر التلقائي.
"""
from __future__ import annotations

from typing import Any, Dict

from .caption import empty_template_lines

OFF = "النشر التلقائي مطفأ — ينشر بيدك"
BACKLOG = "التطبيق كان مسكّر وقت وصول المنشور — ينشر بيدك"
NO_PHOTO = "منشور بلا صورة — ينشر بيدك"
BLANK = "بلوك التعريف فاضي — ناطر تدقيق"
REVIEW = "ناطر تدقيقك قبل النشر"


def why_waiting(row: Dict[str, Any], settings, now_ts: int = 0) -> str:
    """جملة قصيرة: ليش هذا المنشور ما انشر لحاله. فاضي = ماكو مانع."""
    if not row:
        return ""
    status = str(row.get("status") or "")
    if status in ("sent", "ignored"):
        return ""
    if not getattr(settings, "auto_publish", False):
        return OFF
    if int(row.get("needs_review") or 0):
        if empty_template_lines(row.get("text_final") or ""):
            return BLANK
        return REVIEW
    if not (row.get("file_id") or "").strip() and not getattr(settings, "text_only_auto", True):
        return NO_PHOTO
    if not int(row.get("auto") or 0):
        return BACKLOG
    reason = (row.get("wait_reason") or "").strip()
    if reason:
        return reason
    return ""


def summarize(rows, settings) -> tuple:
    """جملة وحدة عن كل المنشورات الواقفة، وشنو يسوي المستخدم.

    يرجع (النص، الإجراء): الإجراء "auto_on" إذا السبب هو النشر التلقائي المطفأ،
    يعني زر واحد يشغّله وينحلّ كل شي.
    """
    held = [r for r in (rows or []) if str(r.get("status") or "") == "held"]
    if not held:
        return "", ""
    counts = {}
    for row in held:
        reason = why_waiting(row, settings) or "باقي على الفاصل — ينشر بوقته"
        counts[reason] = counts.get(reason, 0) + 1
    reason = max(counts.items(), key=lambda kv: kv[1])[0]
    head = ("%d منشورات منتظرة — السبب: %s" % (len(held), reason)) if len(held) > 1 else reason
    return head, ("auto_on" if reason == OFF else "")


def destination_warning(settings) -> tuple:
    """النشر التلقائي شغّال بس الوجهة «أرسل إليّ»؟ يعني ماكو شي ينزل بالقناة.

    النشر اليدوي والتلقائي يمشون على نفس دالة الوجهة — فالفرق بينهم مو بالكود،
    هو بمفتاح الوجهة. هذا السطر يخلّي السبب ظاهر بضغطة.
    """
    if not getattr(settings, "auto_publish", False):
        return "", ""
    if not getattr(settings, "send_to_me", False):
        return "", ""
    return ("النشر التلقائي شغّال بس الوجهة «أرسل إليّ» — يعني المنشور يوصللك أنت "
            "وما ينزل بالقناة.", "to_channel")
