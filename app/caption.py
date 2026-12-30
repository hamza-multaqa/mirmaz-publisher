# -*- coding: utf-8 -*-
"""تعبئة بيانات المكتبة في نص منشور مرمزان.

الدالة الأساسية: build_caption(text, handle, phone) -> نص جديد.
لا يلمس أي شيء غير القيمتين المطلوبتين (وتنسيقات النص إن وجدت).
"""
from __future__ import annotations

import re
from typing import List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# تطبيع عربي للمقارنة فقط (النص الأصلي لا يتغير)
# ---------------------------------------------------------------------------

_TATWEEL = 0x0640
_DIACRITICS = (
    set(range(0x064B, 0x0660))
    | {0x0670, 0x0653, 0x0654, 0x0655, 0x0656, 0x0657, 0x0658}
    | set(range(0x06D6, 0x06EE))
    | set(range(0x0610, 0x061B))
)
_ZERO_WIDTH = {0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x202A, 0x202B, 0x202C, 0xFEFF}

_FOLD = {
    ord("أ"): "ا", ord("إ"): "ا", ord("آ"): "ا", ord("ٱ"): "ا", ord("ٲ"): "ا",
    ord("ى"): "ي", ord("ئ"): "ي", ord("ؤ"): "و", ord("ة"): "ه",
    ord("ی"): "ي", ord("ې"): "ي", ord("ە"): "ه", ord("ھ"): "ه",
    ord("گ"): "ك", ord("ک"): "ك", ord("ڪ"): "ك",
    ord("پ"): "ب", ord("چ"): "ج", ord("ڤ"): "ف", ord("ژ"): "ز", ord("ۀ"): "ه",
}

# «معرّف تليكرام المكتبة» بكل تهجئاتها: تليكرام / تليگرام / تلغرام / تلگرام /
# تيليجرام / تلجرام ...  وبعد التطبيع كلها تصبح: ت ل [ي] ل [ي] (ك|غ|ج|ق) ر ا م
_RE_TG = re.compile(r"معر?ف\s*ت[ي]?ل[ي]?\s*(?:ك|غ|ج|ق)?رام\s*المكتبه")
# «رقم واتساب المكتبة»: واتساب / وتساب / واتس اب / واتساپ / whatsapp
_RE_WA = re.compile(
    r"رقم\s*(?:واتس|وتس)\s*[اآ]?ب\s*المكتبه"
    r"|رقم\s*whats\s*app\s*المكتبه"
    r"|رقم\s*واتس\s*اب\s*المكتبه"
)
# «للحجز والاستفسار»
_RE_HEAD = re.compile(r"للحجز\s*و\s*ال?استفسار")

# لابل ببداية السطر ينتهي بنقطتين، بأي صياغة: «تلگرام :» / «تيليكرام المكتبة:» /
# «Telegram:» — أي موظف أو مصدر جديد يكتبه على طريقته.
# نسمح بشوية كلمات قبل الكلمة المفتاحية وبشوية كلمات بعدها، بس لازم نقطتين.
_RE_TG_LINE = re.compile(
    r"^[^:\n]{0,24}?(?:ت[ي]?ل[ي]?\s*(?:ك|غ|ج|ق)?رام|telegram|\btg\b)"
    r"[^:\n]{0,16}?:", re.IGNORECASE
)
_RE_WA_LINE = re.compile(
    r"^[^:\n]{0,24}?(?:(?:واتس|وتس)\s*[اآ]?ب(?:\s*اب)?|whats\s*app|\bwa\b)"
    r"[^:\n]{0,16}?:", re.IGNORECASE
)

# قيمة موجودة بالنص بلا لابل: معرّف تليكرام أو رقم تلفون — نبدّلها بمكانها
_RE_HANDLE_TOKEN = re.compile(r"(?<![\w@/.])@[A-Za-z0-9_.]{3,}")
_RE_PHONE_TOKEN = re.compile(r"(?<![\d+])\+?\d[\d \t\-()]{7,}\d(?![\d])")
_RE_DATEISH = re.compile(r"^\d{1,4}[-/]\d{1,2}[-/]\d{2,4}$")

# المنشور بيه بلوك تعريفي من عند المصدر نفسه (مثل «احجز مقعدك الآن عبر مكتبة :»)
# — هيك ما نضيف بلوك ثاني بنهاية المنشور.
_RE_OWN_BLOCK = re.compile(r"(?:احجز|للحجز|الحجز|احصل|اطلب|تواصل).{0,60}(?:مكتبه|مكتبتنا)")

# سطر لابل بقي فاضي (بلا معرّف ولا رقم) — ما ننشر منشور بيه هيك سطر
_RE_EMPTY_TG = re.compile(
    r"^(?:📱\s*)?(?:معر?ف\s*)?(?:ت[ي]?ل[ي]?\s*(?:ك|غ|ج|ق)?رام|telegram|tg)"
    r"\s*(?:المكتبه|مكتبه)?\s*:\s*$", re.IGNORECASE
)
_RE_EMPTY_WA = re.compile(
    r"^(?:📱\s*)?(?:رقم\s*)?(?:(?:واتس|وتس)\s*[اآ]?ب(?:\s*اب)?|whats\s*app|wa)"
    r"\s*(?:المكتبه|مكتبه)?\s*:\s*$", re.IGNORECASE
)

_COLONS = ":：؛٬"

TG_LABEL = "📱 معرّف تليكرام المكتبة:"
WA_LABEL = "📱 رقم واتساب المكتبة:"
HEAD_LINE = "للحجز والاستفسار:"

# البلوك الافتراضي: ينضاف بنهاية المنشورات اللي ما بيها فراغات أصلاً (مثل منشورات أبواب)
DEFAULT_BLOCK = "\n".join([HEAD_LINE, TG_LABEL + " {handle}", WA_LABEL + " {phone}"])


def norm_handle(value: str) -> str:
    v = (value or "").strip()
    if not v:
        return ""
    if v.startswith("@") or v.startswith("http://") or v.startswith("https://") or v.startswith("t.me/"):
        return v
    return "@" + v


def norm_phone(value: str) -> str:
    return (value or "").strip()


def _normalized_view(text: str, start: int, end: int) -> Tuple[str, List[int]]:
    """نص مطبّع للفترة [start,end) مع خريطة لكل حرف إلى موقعه الأصلي."""
    out: List[str] = []
    idx: List[int] = []
    for i in range(start, end):
        ch = text[i]
        o = ord(ch)
        if o in _DIACRITICS or o == _TATWEEL or o in _ZERO_WIDTH:
            continue
        ch = _FOLD.get(o, ch)
        out.append(ch)
        idx.append(i)
    return "".join(out), idx


_EDIT_SEQ = [0]


class _Edit:
    __slots__ = ("start", "end", "repl", "order")

    def __init__(self, start: int, end: int, repl: str):
        _EDIT_SEQ[0] += 1
        self.start = start
        self.end = end
        self.repl = repl
        self.order = _EDIT_SEQ[0]


def _line_spans(text: str) -> List[Tuple[int, int]]:
    """(بداية السطر، نهاية السطر بدون فاصل السطر) لكل سطر."""
    spans: List[Tuple[int, int]] = []
    i = 0
    n = len(text)
    while i <= n:
        j = i
        while j < n and text[j] not in "\r\n":
            j += 1
        spans.append((i, j))
        if j >= n:
            break
        if text[j] == "\r" and j + 1 < n and text[j + 1] == "\n":
            i = j + 2
        else:
            i = j + 1
        if i > n:
            break
    return spans


def _label_hit(text: str, ls: int, le: int, pattern: re.Pattern):
    """يرجع (نهاية اللابل الأصلية، بداية القيمة الأصلية، باقي السطر) أو None."""
    view, idx = _normalized_view(text, ls, le)
    m = pattern.search(view)
    if not m:
        return None
    label_end = idx[m.end() - 1] + 1
    # نبدأ الاستبدال من بعد النقطتين مباشرة (أو من نهاية اللابل إذا ماكو نقطتين)
    p = label_end
    while p < le and text[p] in " \t\u00a0":
        p += 1
    if p < le and text[p] in _COLONS:
        p += 1
    else:
        p = label_end
    return label_end, p, text[p:le]


def _line_hit(text: str, ls: int, le: int, pattern: re.Pattern):
    """لابل قصير ببداية السطر (نفس شكل _label_hit: نهاية اللابل، بداية القيمة، الباقي)."""
    view, idx = _normalized_view(text, ls, le)
    stripped = view.lstrip()
    if not stripped:
        return None
    m = pattern.match(stripped)
    if not m:
        return None
    lead = len(view) - len(stripped)
    end_at = lead + m.end() - 1
    if end_at >= len(idx):
        return None
    label_end = idx[end_at] + 1
    p = label_end
    while p < le and text[p] in " \t\u00a0":
        p += 1
    if p < le and text[p] in _COLONS:
        p += 1
    return label_end, p, text[p:le]


def _short_style(text: str, ls: int, le: int) -> bool:
    """سطر اللابل قصير («تلگرام :») مو الطويل («📱 معرّف تليكرام المكتبة:»)؟"""
    view, _idx = _normalized_view(text, ls, le)
    return "المكتبه" not in view


def _find_labels(text: str, spans):
    """يدوّر اللابلين بأي مكان بالنص (مو بس بالنهاية)، وممكن يكونوا بنفس السطر."""
    tg = wa = None
    for (ls, le) in spans:
        if tg is None:
            hit = _label_hit(text, ls, le, _RE_TG)
            if hit:
                tg = (ls, le, hit)
        if wa is None:
            hit = _label_hit(text, ls, le, _RE_WA)
            if hit:
                wa = (ls, le, hit)
    # ما لقينا اللابل الطويل: نجرّب القصير («تلگرام :» / «واتساب :»)
    if tg is None:
        for (ls, le) in spans:
            hit = _line_hit(text, ls, le, _RE_TG_LINE)
            if hit:
                tg = (ls, le, hit)
                break
    if wa is None:
        for (ls, le) in spans:
            hit = _line_hit(text, ls, le, _RE_WA_LINE)
            if hit:
                wa = (ls, le, hit)
                break
    return tg, wa


def _has_own_block(text: str, spans) -> bool:
    """المنشور بيه بلوك تعريفي من عند المصدر («احجز مقعدك الآن عبر مكتبة :»)
    — هيك ما نضيف بلوك ثاني بنهايته."""
    for (ls, le) in spans:
        view, _idx = _normalized_view(text, ls, le)
        if _RE_OWN_BLOCK.search(view):
            return True
    return False


def _find_token(text: str, pattern: re.Pattern, want: str) -> Optional[Tuple[int, int]]:
    """أول قيمة موجودة بالنص تطابق النمط (وغير القيمة المطلوبة أصلاً)."""
    want = (want or "").strip()
    for m in pattern.finditer(text or ""):
        found = m.group(0).strip()
        if found.lstrip("@").lower() == want.lstrip("@").lower():
            continue
        if _RE_DATEISH.match(found):
            continue
        if sum(ch.isdigit() for ch in found) < 9 and pattern is _RE_PHONE_TOKEN:
            continue
        return m.start(), m.end()
    return None


def strip_trailing_block(text: str, block: str) -> str:
    """يشيل بلوك تعريف مكرّر بنهاية النص (لأن القيم انعبّت بمكانها)."""
    body = (block or "").strip("\n").rstrip()
    if not body or not text:
        return text
    out = text.rstrip()
    if not out.endswith(body):
        return text
    head = out[: len(out) - len(body)].rstrip()
    if head and _find_labels(head, _line_spans(head)) != (None, None):
        return head
    return text


_RE_CONTACT_HINT = re.compile(
    r"ت[ي]?ل[ي]?\s*(?:ك|غ|ج|ق)?رام|(?:واتس|وتس)\s*[اآ]?ب(?:\s*اب)?"
    r"|telegram|whats\s*app|t\.me/|@[A-Za-z0-9_]{3,}",
    re.IGNORECASE,
)


def has_contact_hint(text: str) -> bool:
    """النص بيه أثر معلومات تواصل (تلگرام/واتساب/معرّف) — يعني لازم نتحقق منه."""
    return bool(_RE_CONTACT_HINT.search(text or ""))


def empty_template_lines(text: str) -> List[str]:
    """سطور «تلگرام :» أو «واتساب :» اللي بقيت فاضية بعد التعبئة.

    وجودها يعني المنشور راح ينشر ببلوك فاضي — نرفض النشر ونقول السبب.
    """
    out: List[str] = []
    for (ls, le) in _line_spans(text or ""):
        raw = text[ls:le].strip()
        if not raw:
            continue
        view, _idx = _normalized_view(text, ls, le)
        view = view.strip()
        if _RE_EMPTY_TG.match(view) or _RE_EMPTY_WA.match(view):
            out.append(raw)
    return out


def _find_head(text: str, spans) -> Optional[int]:
    for (ls, le) in spans:
        view, _ = _normalized_view(text, ls, le)
        if _RE_HEAD.search(view):
            return ls
    return None


def _find_first_hashtag_line(text: str, spans) -> Optional[int]:
    for (ls, le) in spans:
        if text[ls:le].lstrip().startswith("#"):
            return ls
    return None


def _sep(text: str, pos: int) -> str:
    """فراغ واحد قبل القيمة، إلا إذا كان قبله فراغ أصلاً."""
    if pos > 0 and text[pos - 1] in " \t\u00a0":
        return ""
    return " "


def _apply(text: str, edits: Sequence[_Edit]) -> str:
    out = text
    for ed in sorted(edits, key=lambda e: (e.start, e.order), reverse=True):
        out = out[: ed.start] + ed.repl + out[ed.end:]
    return out


def _map_pos(p: int, edits: Sequence[_Edit], is_end: bool) -> int:
    shift = 0
    for ed in sorted(edits, key=lambda e: e.start):
        if p >= ed.end:
            shift += len(ed.repl) - (ed.end - ed.start)
        elif p <= ed.start:
            break
        else:  # داخل القيمة المستبدلة
            return ed.start + shift + (len(ed.repl) if is_end else 0)
    return p + shift


def _nl(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


_RE_HANDLE_VALUE = re.compile(r"^@?[A-Za-z0-9_.]{3,}")
_RE_PHONE_VALUE = re.compile(r"^\+?[0-9][0-9 \t\-()]{2,}[0-9]")


def _value_span(text: str, ls: int, le: int, hit, kind: str = "handle") -> Tuple[int, int]:
    """وين نكتب القيمة بالضبط.

    - سطر فاضي ورا اللابل → نكتب مكانه.
    - ورا اللابل قيمة قديمة (معرّف أو رقم) → نبدّل القيمة وحدها.
    - ورا اللابل نص ثاني (جملة، إيموجي، لابل ثاني) → نضيف بعد النقطتين وما نمسح شي.
    """
    _label_end, p, rest = hit
    stripped = rest.lstrip()
    lead = len(rest) - len(stripped)
    if not stripped:
        return p, le
    pattern = _RE_HANDLE_VALUE if kind == "handle" else _RE_PHONE_VALUE
    m = pattern.match(stripped)
    if m:
        view, _idx = _normalized_view(stripped[: m.end()], 0, m.end())
        if not (_RE_TG.search(view) or _RE_WA.search(view)):
            start = p + lead
            return start, start + m.end()
    return p, p


def _compute_edits(text: str, handle: str, phone: str,
                   block_text: str = "", allow_append: bool = True) -> List[_Edit]:
    """كل التعديلات المطلوبة على النص (تُستخدم للنص والتنسيقات سوية).

    block_text: بلوك التعريف الجاهز (نص) اللي ينضاف إذا المنشور ما بيه فراغات.
    """
    handle = norm_handle(handle)
    phone = norm_phone(phone)
    spans = _line_spans(text)
    edits: List[_Edit] = []
    tg, wa = _find_labels(text, spans)

    nl = _nl(text)
    if tg and handle:
        ls, le, hit = tg
        start, end = _value_span(text, ls, le, hit, "handle")
        edits.append(_Edit(start, end, _sep(text, start) + handle))
    if wa and phone:
        ls, le, hit = wa
        start, end = _value_span(text, ls, le, hit, "phone")
        edits.append(_Edit(start, end, _sep(text, start) + phone))
    # سطر ناقص: نضيفه جنب أخوه، بنفس شكل اللابل الموجود
    if tg and not wa and phone:
        ls, le, _hit = tg
        label = "واتساب : " if _short_style(text, ls, le) else (WA_LABEL + " ")
        edits.append(_Edit(le, le, nl + label + phone))
    if wa and not tg and handle:
        ls, le, _hit = wa
        label = "تلگرام : " if _short_style(text, ls, le) else (TG_LABEL + " ")
        edits.append(_Edit(ls, ls, label + handle + nl))
    # ماكو لابل: ندوّر القيمة نفسها وين ما كانت ونبدّلها بمكانها
    if not tg and handle:
        span = _find_token(text, _RE_HANDLE_TOKEN, handle)
        if span:
            edits.append(_Edit(span[0], span[1], handle))
    if not wa and phone:
        span = _find_token(text, _RE_PHONE_TOKEN, phone)
        if span:
            edits.append(_Edit(span[0], span[1], phone))

    if edits or not allow_append:
        return edits

    # ماكو فراغات (منشورات أبواب وأمثالها): بلوك التعريف
    head_at = _find_head(text, spans)
    block = block_text or ""
    if block:
        if head_at is not None:
            first, _mid, rest = block.partition("\n")
            view, _idx = _normalized_view(first, 0, len(first))
            if _RE_HEAD.search(view):
                block = rest          # العنوان موجود أصلاً، ما نكرره
    else:
        lines = []
        if head_at is None:
            lines.append(HEAD_LINE)
        if handle:
            lines.append(TG_LABEL + " " + handle)
        if phone:
            lines.append(WA_LABEL + " " + phone)
        block = nl.join(lines)
    block = block.strip("\n").rstrip()
    if not block:
        return edits
    if head_at is not None:
        head_end = next((le for (ls, le) in spans if ls == head_at), len(text))
        edits.append(_Edit(head_end, head_end, nl + block))
        return edits
    prefix = ""
    if text:
        prefix = "" if text.endswith(nl + nl) else (nl if text.endswith(nl) else nl + nl)
    edits.append(_Edit(len(text), len(text), prefix + block))
    return edits


def render_block(template: str, handle: str, phone: str) -> str:
    """يحوّل قالب البلوك لنص جاهز (بلا لمس نص المنشور نفسه)."""
    t = template or ""
    if not t.strip():
        return ""
    t = t.replace("{handle}", norm_handle(handle) or "").replace("{phone}", norm_phone(phone) or "")
    return t.strip("\n").rstrip()


def _append_sep(text: str) -> str:
    if not text:
        return ""
    if text.endswith("\n\n"):
        return ""
    if text.endswith("\n"):
        return "\n"
    return "\n\n"


def compose_ex(text: str, handle: str, phone: str, block: str = "",
               append_block: bool = True) -> tuple:
    """يرجع (النص النهائي، الطريقة).

    الطريقة:
      fill      — لقى سطور «معرّف تليكرام المكتبة / رقم واتساب المكتبة» وعبّاهن (منشورات مرمزان)
      append    — ماكو فراغات، فانضاف بلوك التعريف بنهاية النص (منشورات أبواب) — يحتاج تدقيق
      untouched — ماكو لا فراغات ولا بلوك مفعّل، النص مثل ما هو
    """
    text = text or ""
    handle = norm_handle(handle)
    phone = norm_phone(phone)
    if not handle and not phone:
        return text, "untouched"
    spans = _line_spans(text)
    # ١) تعبئة بمكانها: لابل معروف، أو قيمة موجودة بالنص
    fill_edits = _compute_edits(text, handle, phone, allow_append=False)
    if fill_edits:
        out = _apply(text, fill_edits)
        out = strip_trailing_block(out, render_block(block or DEFAULT_BLOCK, handle, phone))
        return out, "fill", ""
    # المنشور عنده بلوكه التعريفي من المصدر: نعبّي مكانه بس، وما نضيف بلوك ثاني
    if _has_own_block(text, spans):
        return text, "untouched", ""
    body = render_block(block or DEFAULT_BLOCK, handle, phone) if append_block else ""
    if not body:
        return text, "untouched", ""
    return _apply(text, _compute_edits(text, handle, phone, body)), "append", body


def compose(text: str, handle: str, phone: str, block: str = "",
            append_block: bool = True) -> tuple:
    """(النص النهائي، الطريقة) — التفاصيل بـcompose_ex."""
    out, how, _used = compose_ex(text, handle, phone, block, append_block)
    return out, how


def build_caption(text: str, handle: str, phone: str, block: str = "",
                  append_block: bool = True) -> str:
    """يرجع النص النهائي مع تعبئة المعرّف والرقم (أو بلوك التعريف بنهاية النص)."""
    return compose(text, handle, phone, block, append_block)[0]


# ---------------------------------------------------------------------------
# إعادة تثبيت تنسيقات تليكرام على النص الجديد
# ---------------------------------------------------------------------------
# Bot API يقيس الإزاحات بـUTF-16، وبايثون يقيسها بحروف Unicode.
# (الإيموجي الوحدة الواحدة عنده حرفين بـUTF-16، فبلا هذا التحويل تنزاح التنسيقات.)


def _u16_len(ch: str) -> int:
    return 2 if ord(ch) > 0xFFFF else 1


def _u16_map(text: str):
    """خريطة: كل وحدة UTF-16 → موقعها بحروف بايثون (والنهاية زايدة وحدة)."""
    out = []
    for i, ch in enumerate(text):
        for _ in range(_u16_len(ch)):
            out.append(i)
    out.append(len(text))
    return out


def u16_to_py(text: str, off: int) -> int:
    if off <= 0:
        return 0
    m = _u16_map(text)
    return m[off] if off < len(m) else len(text)


def py_to_u16(text: str, idx: int) -> int:
    if idx <= 0:
        return 0
    return sum(_u16_len(ch) for ch in text[:idx])


def rebase_entities(entities, original: str, new_text: str, handle: str, phone: str,
                    block_text: str = ""):
    """يرجع entities بصيغة Bot API بعد ما تزيح مواقعها على النص الجديد."""
    if not entities:
        return []
    edits = _compute_edits(original, handle, phone, block_text)
    out = []
    for ent in entities:
        if not isinstance(ent, dict):
            continue
        raw_off = int(ent.get("offset") or 0)
        raw_len = int(ent.get("length") or 0)
        if raw_len <= 0:
            continue
        start = u16_to_py(original, raw_off)
        end = u16_to_py(original, raw_off + raw_len)
        if end <= start:
            continue
        ns = _map_pos(start, edits, False)
        ne = _map_pos(end, edits, True)
        if ne <= ns:
            continue
        off = py_to_u16(new_text, ns)
        length = py_to_u16(new_text, ne) - off
        if length <= 0:
            continue
        item = dict(ent)
        item["offset"] = off
        item["length"] = length
        out.append(item)
    return out


def entities_len(text: str, entities) -> int:
    """أبعد نقطة يلمسها أي تنسيق (بـUTF-16) — نستعملها للتأكد إنها داخل النص."""
    end = 0
    for ent in entities or []:
        if isinstance(ent, dict):
            end = max(end, int(ent.get("offset") or 0) + int(ent.get("length") or 0))
    return end
