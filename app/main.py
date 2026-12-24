# -*- coding: utf-8 -*-
"""نقطة تشغيل التطبيق."""
from __future__ import annotations

import sys

from PySide6.QtCore import QLockFile, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QMenu, QMessageBox, QSystemTrayIcon)

from app import autostart
from app.config import Settings
from app.paths import APP_TITLE, app_data_dir, assets_dir, setup_logging
from app.store import Store
from app.telegram_worker import TelegramWorker
from app.ui.main_window import MainWindow
from app.ui.setup_wizard import SetupWizard
from app.ui.theme import apply_theme


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("MultaqaPublisher")
    app.setApplicationDisplayName(APP_TITLE)
    app.setLayoutDirection(Qt.RightToLeft)
    app.setQuitOnLastWindowClosed(False)
    log = setup_logging()
    apply_theme(app)

    icon = QIcon(str(assets_dir() / "icon.png"))
    app.setWindowIcon(icon)

    lock = QLockFile(str(app_data_dir() / "app.lock"))
    lock.setStaleLockTime(30000)
    if not lock.tryLock(300):
        QMessageBox.information(None, APP_TITLE, "البرنامج مفتوح من قبل. دوّره بالمهمات.")
        return 0

    settings = Settings.load()
    store = Store()
    interrupted = store.recover_interrupted()
    if interrupted:
        log.info("رسائل كان نشرها منقطع: %d", interrupted)
    log.info("بدء التشغيل — التلقائي=%s القناة=%s", settings.auto_publish, settings.target_label())

    worker = TelegramWorker(settings, store)
    worker.start()

    win = MainWindow(settings, store, worker)
    win.setWindowIcon(icon)

    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip(APP_TITLE)
    menu = QMenu()
    act_open = menu.addAction("افتح البرنامج")
    act_auto = menu.addAction("النشر التلقائي: " + ("شغّال" if settings.auto_publish else "مطفأ"))
    menu.addSeparator()
    act_quit = menu.addAction("خروج")
    tray.setContextMenu(menu)
    tray.show()

    def show_win() -> None:
        win.showNormal()
        win.raise_()
        win.activateWindow()

    def quit_app() -> None:
        worker.stop()
        worker.wait(3000)
        tray.hide()
        app.quit()

    act_open.triggered.connect(show_win)
    act_quit.triggered.connect(quit_app)
    act_auto.triggered.connect(lambda: (show_win(), win._toggle_auto(not settings.auto_publish)))
    tray.activated.connect(
        lambda reason: show_win() if reason == QSystemTrayIcon.DoubleClick else None
    )

    def on_item(data: dict) -> None:
        if tray.isVisible():
            tray.showMessage(
                "منشور جديد من مرمزان",
                "وصل منشور وناطرك. افتح البرنامج وشوفه قبل النشر.",
                QSystemTrayIcon.Information, 6000,
            )

    def on_post(result: dict) -> None:
        if tray.isVisible():
            ok = result.get("status") == "sent"
            tray.showMessage(
                "اننشر بالقناة" if ok else "فشل النشر",
                (result.get("error") or "تم النشر.") if not ok else "المنشور صار بالقناة.",
                QSystemTrayIcon.Information if ok else QSystemTrayIcon.Warning, 5000,
            )
            act_auto.setText("النشر التلقائي: " + ("شغّال" if settings.auto_publish else "مطفأ"))

    worker.sig_item.connect(on_item)
    worker.sig_post.connect(on_post)

    opened = {"wizard": False}

    def open_wizard() -> None:
        if opened["wizard"]:
            return
        opened["wizard"] = True
        wiz = SetupWizard(settings, worker, win)
        wiz.prefill()
        wiz.exec()
        opened["wizard"] = False
        win.refresh()
        act_auto.setText("النشر التلقائي: " + ("شغّال" if settings.auto_publish else "مطفأ"))

    def on_state(state: str, _detail: str) -> None:
        if state == "need_login" and not opened["wizard"]:
            open_wizard()

    worker.sig_state.connect(on_state)

    if settings.setup_done and settings.has_credentials():
        worker.start_connect()
        win.show()
    else:
        win.show()
        open_wizard()

    if autostart.is_supported() and settings.autostart != autostart.is_enabled():
        autostart.set_enabled(settings.autostart)

    code = app.exec()
    try:
        store.close()
    except Exception:
        pass
    return code


if __name__ == "__main__":
    sys.exit(main())
