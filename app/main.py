# -*- coding: utf-8 -*-
"""نقطة تشغيل التطبيق."""
from __future__ import annotations

import sys

from PySide6.QtCore import QLockFile, QTimer, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from app import autostart, tls, update
from app.bot_worker import BotWorker
from app.config import Settings, snapshot_data
from app.paths import APP_TITLE, APP_VERSION, app_data_dir, assets_dir, setup_logging
from app.store import Store
from app.ui.checklist import ChecklistDialog
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme


def main() -> int:
    # قبل أي شي: إذا أكو نسخة أحدث متحققة بالقرص، افتحها واخرج. البرنامج الشغّال ما
    # يكتب على مجلده، فالتحديث ما ينحجب بقفل ملف ولا صلاحية ولا برنامج حماية.
    if update.handoff_if_newer(APP_VERSION):
        return 0
    handoff_error = update.LAST_ERROR
    update.clear_leftovers()
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("MultaqaPublisher")
    app.setApplicationDisplayName(APP_TITLE)
    app.setLayoutDirection(Qt.RightToLeft)
    app.setQuitOnLastWindowClosed(False)
    log = setup_logging()
    tls.enable_system_trust()
    try:
        import urllib.request as _ur

        log.info("بروكسي النظام: %s", _ur.getproxies())
    except Exception:
        pass
    apply_theme(app)

    icon = QIcon(str(assets_dir() / "icon.png"))
    app.setWindowIcon(icon)

    lock = QLockFile(str(app_data_dir() / "app.lock"))
    lock.setStaleLockTime(30000)
    if not lock.tryLock(300):
        if any(str(a).startswith(autostart.BOOT_FLAG) for a in sys.argv[1:]):
            # إقلاع مع الويندوز والبرنامج مفتوح من قبل: نسكّر بسكوت بلا أي نافذة.
            log.info("تشغيل مع الويندوز: البرنامج مفتوح من قبل — ما نطلّع نافذة")
            return 0
        QMessageBox.information(None, APP_TITLE, "البرنامج مفتوح من قبل. دوّره بالمهمات.")
        return 0

    settings = Settings.load()
    # «يشتغل مع الويندوز» تلقائي دايماً — حتى لو ملف إعدادات قديم بي False.
    if not settings.autostart:
        settings.autostart = True
        try:
            settings.save()
        except Exception:
            pass
    # مسار التركيب الثابت: عليه ينكتب مفتاح «يشتغل مع الويندوز» حتى يصمد بعد التحديث
    try:
        autostart.remember_install(settings)
    except Exception as exc:  # noqa: BLE001
        log.warning("تثبيت مسار البرنامج: %s", exc)
    # نسخة أمان من الإعدادات والسجل قبل أي تشغيل لنسخة جديدة — تحديث ما يضيّع بيانات
    try:
        snap = snapshot_data(APP_VERSION)
        if snap is not None:
            log.info("نسخة أمان من البيانات: %s", snap)
    except Exception as exc:  # noqa: BLE001
        log.warning("نسخة الأمان ما انعملت: %s", exc)
    store = Store()
    interrupted = store.recover_interrupted()
    if interrupted:
        log.info("منشورات كان إرسالها منقطع: %d", interrupted)
    log.info("بدء التشغيل — التلقائي=%s الوجهة=%s", settings.auto_publish,
             settings.destination_label())
    # تشغيل مع الويندوز = بالخلفية بلا نافذة. إذا البرنامج لسه ما انضبط، نطلّع
    # النافذة حتى يشوف شنو ناقص.
    booting = any(str(arg).startswith(autostart.BOOT_FLAG) for arg in sys.argv[1:])
    if booting and not settings.has_bot():
        booting = False

    worker = BotWorker(settings, store)
    # المنشورات المنتظرة: نعيد بناء بلوك التعريف بنص النسخة الحالية قبل أي نشر
    try:
        fixed = worker.rebuild_pending()
        if fixed:
            log.info("تحديث نصوص المنتظرة: %d", fixed)
    except Exception as exc:  # noqa: BLE001
        log.warning("إعادة بناء المنتظرة ما اشتغلت: %s", exc)
    worker.start()

    win = MainWindow(settings, store, worker, handoff_error=handoff_error)
    win.setWindowIcon(icon)

    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip(APP_TITLE)
    menu = QMenu()
    act_open = menu.addAction("افتح البرنامج")
    act_check = menu.addAction("فحص الإعداد")
    act_auto = menu.addAction("النشر التلقائي: " + ("شغّال" if settings.auto_publish else "مطفأ"))
    win.set_auto_action(act_auto)
    menu.addSeparator()
    act_quit = menu.addAction("خروج")
    tray.setContextMenu(menu)
    tray.show()
    if booting:
        # الصينية يمكن ما تكون جاهزة بأول ثواني الإقلاع: نعيد المحاولة، وإذا بقيت
        # مو متاحة نطلّع النافذة حتى ما يبقى البرنامج مخفي بلا وصول.
        def _ensure_tray() -> None:
            if QSystemTrayIcon.isSystemTrayAvailable() and not tray.isVisible():
                tray.show()

        tray_timer = QTimer(app)
        tray_timer.timeout.connect(_ensure_tray)
        tray_timer.start(5000)
        QTimer.singleShot(3000, lambda: tray.showMessage(
            APP_TITLE, "البرنامج اشتغل مع الويندوز — شغّال بالخلفية.",
            QSystemTrayIcon.Information, 5000))
        QTimer.singleShot(25000, lambda: None if QSystemTrayIcon.isSystemTrayAvailable()
                          else win.show())

    def show_win() -> None:
        win.showNormal()
        win.raise_()
        win.activateWindow()

    def quit_app() -> None:
        if win.update_worker is not None:
            win.update_worker.stop()
        worker.stop()
        worker.wait(8000)
        tray.hide()
        app.quit()

    act_open.triggered.connect(show_win)
    act_check.triggered.connect(lambda: (show_win(), win.open_checklist()))
    act_quit.triggered.connect(quit_app)
    act_auto.triggered.connect(lambda: (show_win(), _toggle_auto()))
    tray.activated.connect(
        lambda reason: show_win() if reason == QSystemTrayIcon.DoubleClick else None
    )

    def _toggle_auto() -> None:
        new = not settings.auto_publish
        if new:
            ok = QMessageBox.question(
                win, "تشغيل النشر التلقائي",
                "من هسه، كل منشور يجي من مرمزان راح ينشر لحاله، بلا ما تشوفه.\n\nمتأكد؟",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if ok != QMessageBox.Yes:
                return
        settings.auto_publish = new
        settings.save()
        act_auto.setText("النشر التلقائي: " + ("شغّال" if new else "مطفأ"))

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
                "اننشر" if ok else "فشل النشر",
                (result.get("error") or "تم.") if not ok else "المنشور وصل.",
                QSystemTrayIcon.Information if ok else QSystemTrayIcon.Warning, 5000,
            )

    worker.sig_item.connect(on_item)
    worker.sig_post.connect(on_post)

    # «يشتغل مع الويندوز»: تلقائي دايماً — نكتب المفتاح ونصلّحه بكل تشغيل
    # (بعد تحديث، أو إذا انتقل ملف البرنامج، أو إذا المفتاح انمسح).
    if autostart.is_supported():
        try:
            autostart.refresh(settings, current=sys.executable)
            log.info("التشغيل مع الويندوز: %s", autostart.LAST_STATUS)
        except Exception as exc:  # noqa: BLE001
            log.warning("ضبط التشغيل مع الويندوز: %s", exc)

    if booting:
        log.info("تشغيل مع الويندوز — بالخلفية")
    else:
        win.show()
    if not booting and (not settings.has_bot() or not settings.setup_done):
        dlg = ChecklistDialog(settings, worker, win)
        dlg.exec()
        if settings.has_bot():
            settings.setup_done = True
            settings.save()
            worker.refresh()

    code = app.exec()
    worker.stop()
    try:
        store.close()
    except Exception:
        pass
    return code


if __name__ == "__main__":
    sys.exit(main())
