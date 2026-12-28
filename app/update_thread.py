# -*- coding: utf-8 -*-
"""خيط فحص التحديث: يسأل GitHub وينزّل النسخة الجديدة بلا ما يعلّق الواجهة."""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from . import update


class UpdateThread(QThread):
    """كل شغله قرص وشبكة، فالنافذة ما تنتظر رابط بطيء. الجمل بس هي اللي توصل للشاشة."""

    state = Signal(str)
    ready = Signal(object)
    failed = Signal(str)

    def __init__(self, url, current, config=None, parent=None):
        super().__init__(parent)
        self.url = url
        self.current = current
        self.config = config
        self.stopped = False

    def stop(self) -> None:
        """البرنامج يسكّر: نوقف عند أول قطعة، مو بنص الملف."""
        self.stopped = True

    def run(self) -> None:  # noqa: D401
        try:
            self.state.emit("جاري التحقق من التحديثات…")
            release = update.fetch(self.url, self.config)
            update.note("check: manifest %s / running %s" % (release["version"], self.current))
            if not update.is_newer(release["version"], self.current):
                self.failed.emit("النسخة عندك هي الأحدث (%s)." % self.current)
                return
            version = release["version"]
            self.state.emit("اكو نسخة %s — جاري التنزيل…" % version)

            def progress(pct):
                if self.stopped:
                    raise update.UpdateError("انوقف التحديث")
                self.state.emit("جاري تنزيل النسخة %s… %d%%" % (version, pct))

            staged = update.stage(release, config=self.config, progress=progress)
            if self.stopped:
                return
            self.ready.emit(dict(release, exe=str(staged)))
        except update.UpdateError as error:
            if not self.stopped:
                self.failed.emit(str(error))
        except Exception as error:  # noqa: BLE001
            update.note("check failed: %r" % (error,))
            if not self.stopped:
                self.failed.emit("ما قدرنا نتحقق من التحديث.")
