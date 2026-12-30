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
    if not (row.get("file_id") or "").strip():
        return NO_PHOTO
    if not int(row.get("auto") or 0):
        return BACKLOG
    reason = (row.get("wait_reason") or "").strip()
    if reason:
        return reason
    return ""
