# -*- coding: utf-8 -*-
"""قاعدة البيانات المحلية: منع التكرار + السجل."""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from .paths import db_path

HELD = "held"
SENDING = "sending"
SENT = "sent"
FAILED = "failed"
IGNORED = "ignored"
UNKNOWN = "unknown"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    key           TEXT PRIMARY KEY,
    chat_id       INTEGER,
    msg_id        INTEGER,
    arrived_at    TEXT NOT NULL,
    text_original TEXT,
    text_final    TEXT,
    status        TEXT NOT NULL,
    auto          INTEGER DEFAULT 0,
    posted_msg_id INTEGER,
    posted_at     TEXT,
    error         TEXT,
    media_path    TEXT,
    source_key    TEXT,
    source_label  TEXT
);
CREATE INDEX IF NOT EXISTS idx_items_status ON items(status);
CREATE INDEX IF NOT EXISTS idx_items_arrived ON items(arrived_at);
CREATE TABLE IF NOT EXISTS seen_chats (
    chat_id    INTEGER PRIMARY KEY,
    username   TEXT,
    name       TEXT,
    first_seen TEXT,
    last_seen  TEXT,
    msg_count  INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS kv (
    k TEXT PRIMARY KEY,
    v TEXT
);
"""

_NEW_COLUMNS = (
    ("media_path", "TEXT"),
    ("source_key", "TEXT"),
    ("source_label", "TEXT"),
    ("update_id", "INTEGER"),
    ("file_id", "TEXT"),
    ("entities", "TEXT"),
    ("edited", "INTEGER DEFAULT 0"),
    ("composed", "INTEGER DEFAULT 0"),
    ("block_used", "TEXT"),
    ("needs_review", "INTEGER DEFAULT 0"),
    ("due_at", "INTEGER"),
    ("wait_reason", "TEXT"),
    ("hold_until", "INTEGER"),
)


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Store:
    def __init__(self, path: Optional[Path] = None):
        self.path = path or db_path()
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(_SCHEMA)
            for col, ctype in _NEW_COLUMNS:
                try:
                    self._conn.execute("ALTER TABLE items ADD COLUMN %s %s" % (col, ctype))
                except Exception:
                    pass
            self._conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_items_update "
                "ON items(update_id) WHERE update_id IS NOT NULL"
            )
            self._conn.commit()

    # -- داخلي -----------------------------------------------------------
    def _exec(self, sql: str, args=()):
        with self._lock:
            cur = self._conn.execute(sql, args)
            self._conn.commit()
            return cur

    def _one(self, sql: str, args=()) -> Optional[Dict]:
        with self._lock:
            row = self._conn.execute(sql, args).fetchone()
        return dict(row) if row else None

    # -- kv ---------------------------------------------------------------
    def kv_get(self, key: str, default: str = "") -> str:
        row = self._one("SELECT v FROM kv WHERE k = ?", (key,))
        return row["v"] if row else default

    def kv_set(self, key: str, value) -> None:
        self._exec("INSERT OR REPLACE INTO kv(k, v) VALUES(?, ?)", (key, str(value)))

    # -- المحادثات اللي شافها البوت ---------------------------------------
    def remember_chat(self, chat_id: int, username: str, name: str,
                      when: Optional[str] = None) -> None:
        """يسجّل أي محادثة يجي منها منشور — حتى نعرف منو المصادر الحقيقية."""
        if not chat_id:
            return
        when = when or now_str()
        with self._lock:
            row = self._conn.execute(
                "SELECT chat_id FROM seen_chats WHERE chat_id = ?", (int(chat_id),)
            ).fetchone()
            if row:
                self._exec(
                    "UPDATE seen_chats SET username = ?, name = ?, last_seen = ?,"
                    " msg_count = msg_count + 1 WHERE chat_id = ?",
                    (username or "", name or "", when, int(chat_id)),
                )
            else:
                self._exec(
                    "INSERT INTO seen_chats (chat_id, username, name, first_seen, last_seen,"
                    " msg_count) VALUES (?,?,?,?,?,1)",
                    (int(chat_id), username or "", name or "", when, when),
                )

    def seen_chats(self, limit: int = 50) -> List[Dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM seen_chats ORDER BY last_seen DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    # -- الاستعلام --------------------------------------------------------
    def is_known(self, key: str) -> bool:
        return self._one("SELECT 1 AS x FROM items WHERE key = ?", (key,)) is not None

    def has_update(self, update_id: Optional[int]) -> bool:
        if not update_id:
            return False
        return self._one("SELECT 1 AS x FROM items WHERE update_id = ?", (int(update_id),)) is not None

    def get(self, key: str) -> Optional[Dict]:
        return self._one("SELECT * FROM items WHERE key = ?", (key,))

    def items(self, limit: int = 300) -> List[Dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM items ORDER BY arrived_at DESC, rowid DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def pending(self) -> List[Dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM items WHERE status IN (?,?,?) "
                "ORDER BY arrived_at DESC, rowid DESC LIMIT 100",
                (HELD, FAILED, UNKNOWN),
            ).fetchall()
        return [dict(r) for r in rows]

    def count_pending(self) -> int:
        row = self._one(
            "SELECT COUNT(*) AS c FROM items WHERE status IN (?,?,?)",
            (HELD, FAILED, UNKNOWN),
        )
        return int(row["c"]) if row else 0

    def last_sent(self) -> Optional[Dict]:
        return self._one(
            "SELECT * FROM items WHERE status = ? ORDER BY posted_at DESC LIMIT 1", (SENT,)
        )

    def stats(self) -> Dict[str, int]:
        out = {HELD: 0, SENT: 0, FAILED: 0, IGNORED: 0, UNKNOWN: 0, SENDING: 0}
        with self._lock:
            for row in self._conn.execute("SELECT status, COUNT(*) AS c FROM items GROUP BY status"):
                out[str(row["status"])] = int(row["c"])
        return out

    def count_today(self) -> int:
        today = datetime.now().strftime("%Y-%m-%d")
        row = self._one(
            "SELECT COUNT(*) AS c FROM items WHERE arrived_at LIKE ?", (today + "%",)
        )
        return int(row["c"]) if row else 0

    # -- الكتابة ----------------------------------------------------------
    def add(
        self,
        key: str,
        chat_id: int,
        msg_id: int,
        text_original: str,
        text_final: str,
        status: str = HELD,
        auto: bool = False,
        source_key: str = "",
        source_label: str = "",
        arrived_at: Optional[str] = None,
        update_id: Optional[int] = None,
        file_id: str = "",
        entities: str = "",
        composed: bool = False,
        block_used: str = "",
        needs_review: bool = False,
    ) -> bool:
        """يسجّل الرسالة. يرجع False إذا كانت مسجّلة من قبل (تكرار)."""
        with self._lock:
            if self.is_known(key):
                return False
            if update_id and self.has_update(update_id):
                return False
            try:
                self._exec(
                    "INSERT INTO items (key, chat_id, msg_id, arrived_at, text_original,"
                    " text_final, status, auto, source_key, source_label, update_id,"
                    " file_id, entities, composed, block_used, needs_review)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (key, chat_id, msg_id, arrived_at or now_str(), text_original,
                     text_final, status, int(auto), source_key, source_label,
                     int(update_id) if update_id else None, file_id or "", entities or "",
                     int(composed), block_used or "", int(bool(needs_review))),
                )
            except sqlite3.IntegrityError:
                return False
            return True

    def set_media(self, key: str, path: str) -> None:
        self._exec("UPDATE items SET media_path = ? WHERE key = ?", (path, key))

    def set_needs_review(self, key: str, value: bool) -> None:
        self._exec("UPDATE items SET needs_review = ? WHERE key = ?", (int(bool(value)), key))

    def set_hold(self, key: str, until: int) -> None:
        """أرضية ثابتة: ما ينشر قبل هذا الوقت (تأخير النشر). ما يلمسها ترتيب الطابور."""
        self._exec("UPDATE items SET hold_until = ? WHERE key = ?", (int(until), key))

    def set_due(self, key: str, due_at: int) -> None:
        """وقت النشر المؤجّل (epoch ثواني)."""
        self._exec("UPDATE items SET due_at = ? WHERE key = ?", (int(due_at), key))

    def clear_due(self, key: str) -> None:
        self._exec("UPDATE items SET due_at = NULL WHERE key = ?", (key,))

    def set_wait_reason(self, key: str, text: str) -> None:
        """سبب الانتظار اللي ينعرض على البطاقة (فاضي = ينشر بوقته)."""
        self._exec("UPDATE items SET wait_reason = ? WHERE key = ?", (text or "", key))

    def schedulable(self, limit: int = 100) -> List[Dict]:
        """منشورات مؤهّلة للنشر التلقائي، من الأقدم للأحدث."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM items WHERE status = ? AND needs_review = 0 AND auto = 1"
                " ORDER BY arrived_at, rowid LIMIT ?",
                (HELD, int(limit)),
            ).fetchall()
        return [dict(r) for r in rows]

    def last_publish_ts(self) -> int:
        """وقت آخر منشور اننشر فعلاً (epoch). صفر = ماكو شي منشور."""
        row = self._one(
            "SELECT MAX(posted_at) AS t FROM items WHERE status = ?", (SENT,)
        )
        raw = (row or {}).get("t") or ""
        try:
            return int(datetime.strptime(str(raw), "%Y-%m-%d %H:%M:%S").timestamp())
        except Exception:
            return 0

    def count_published(self, source_key: str, since: str) -> int:
        """كم منشور اننشر من هذا المصدر من وقت `since` (نص بنفس صيغة posted_at)."""
        row = self._one(
            "SELECT COUNT(*) AS c FROM items WHERE status = ? AND source_key = ?"
            " AND posted_at IS NOT NULL AND posted_at >= ?",
            (SENT, source_key or "", since),
        )
        return int(row["c"]) if row else 0

    def due(self, now_ts: int) -> List[Dict]:
        """المنشورات اللي خلص وقت تأخيرها وبعدها بالانتظار."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM items WHERE status = ? AND due_at IS NOT NULL"
                " AND due_at <= ? AND needs_review = 0 ORDER BY due_at, rowid",
                (HELD, int(now_ts)),
            ).fetchall()
        return [dict(r) for r in rows]

    def rearm_pending(self, since: str, need_photo: bool = True) -> int:
        """منشورات وصلت والتطبيق مسكّر: نرجّعها للنشر التلقائي إذا عمرها داخل المدة."""
        sql = ("UPDATE items SET auto = 1 WHERE status = ? AND COALESCE(auto, 0) = 0"
               " AND COALESCE(needs_review, 0) = 0 AND arrived_at >= ?")
        if need_photo:
            sql += " AND file_id IS NOT NULL AND file_id <> ''"
        cur = self._exec(sql, (HELD, since))
        return cur.rowcount or 0

    def pending_for_rebuild(self, limit: int = 500) -> List[Dict]:
        """منشورات لسه بالانتظار، نصّها انبنى بنسخة قديمة، وما عدّلها هو بيده."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT key, text_original, text_final, source_key FROM items"
                " WHERE status = ? AND COALESCE(edited, 0) = 0"
                " AND text_original IS NOT NULL AND text_original <> ''"
                " ORDER BY arrived_at, rowid LIMIT ?",
                (HELD, int(limit)),
            ).fetchall()
        return [dict(r) for r in rows]

    def set_composed(self, key: str, value: bool) -> None:
        self._exec("UPDATE items SET composed = ? WHERE key = ?", (int(bool(value)), key))

    def set_file_id(self, key: str, file_id: str) -> None:
        self._exec("UPDATE items SET file_id = ? WHERE key = ?", (file_id or "", key))

    def update_text(self, key: str, text_final: str) -> None:
        self._exec("UPDATE items SET text_final = ?, edited = 1 WHERE key = ?", (text_final, key))

    def replace_from_source(self, key: str, text_original: str, text_final: str,
                            block_used: str = "", needs_review: bool = False) -> None:
        """نص جديد جاي من المصدر نفسه (تعديل منشور) — مو تعديل المستخدم."""
        self._exec(
            "UPDATE items SET text_original = ?, text_final = ?, edited = 0,"
            " block_used = ?, needs_review = ? WHERE key = ?",
            (text_original, text_final, block_used, int(bool(needs_review)), key),
        )

    def mark_sending(self, key: str) -> None:
        self._exec("UPDATE items SET status = ? WHERE key = ?", (SENDING, key))

    def finish(
        self,
        key: str,
        status: str,
        posted_msg_id: Optional[int] = None,
        error: Optional[str] = None,
    ) -> None:
        self._exec(
            "UPDATE items SET status = ?, posted_msg_id = COALESCE(?, posted_msg_id),"
            " posted_at = ?, error = ? WHERE key = ?",
            (status, posted_msg_id, now_str(), error, key),
        )

    def set_status(self, key: str, status: str, error: Optional[str] = None) -> None:
        self._exec("UPDATE items SET status = ?, error = ? WHERE key = ?", (status, error, key))

    def recover_interrupted(self) -> int:
        """أي إرسال انقطع (تطبيق انطفأ بالنص) يصير unknown - ما نعيده تلقائياً."""
        cur = self._exec("UPDATE items SET status = ? WHERE status = ?", (UNKNOWN, SENDING))
        return cur.rowcount or 0

    def clear_all(self) -> None:
        self._exec("DELETE FROM items")

    def close(self) -> None:
        with self._lock:
            self._conn.close()
