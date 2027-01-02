# -*- coding: utf-8 -*-
"""صفحة الإعدادات: التوكن، القناة، بيانات المكتبة، المصادر."""
from __future__ import annotations


from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from .. import autostart
from ..caption import DEFAULT_BLOCK
from ..config import DEFAULT_HANDLE, DEFAULT_SOURCE, DEFAULT_WHATSAPP, Settings, Source
from ..paths import APP_TITLE, APP_VERSION
from .theme import C
from .widgets import Separator, ToggleSwitch, button, card, h1, h2, muted


class BlockDialog(QDialog):
    """محرر بلوك التعريف لمصدر معيّن."""

    def __init__(self, src: Source, parent=None):
        super().__init__(parent)
        self.src = src
        self.setWindowTitle("بلوك التعريف — @" + src.key.lstrip("@"))
        self.setMinimumSize(520, 520)
        self.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)
        lay.addWidget(h2("شنو ينضاف إذا المنشور ما بيه فراغات؟"))
        lay.addWidget(muted(
            "منشورات مرمزان بيها سطور «معرّف تليكرام المكتبة» و«رقم واتساب المكتبة» — "
            "هذيك تنعبّى لحالها وما ينلمس نصهم. "
            "أما منشورات أبواب ما بيها فراغات، فهذا البلوك ينضاف بنهاية المنشور مثل ما هو مكتوب هنا."
        ))
        self.in_block = QPlainTextEdit()
        self.in_block.setLayoutDirection(Qt.RightToLeft)
        self.in_block.setPlainText(src.block or DEFAULT_BLOCK)
        self.in_block.setMinimumHeight(190)
        lay.addWidget(self.in_block)
        lay.addWidget(muted("استعمل {handle} مكان معرّف تليكرام، و{phone} مكان رقم الواتساب."))
        self.chk = QCheckBox("أضف البلوك إذا المنشور ما بيه فراغات")
        self.chk.setChecked(bool(src.append_block))
        lay.addWidget(self.chk)
        foot = QHBoxLayout()
        reset = button("رجّع الافتراضي", "ghost")
        reset.clicked.connect(lambda: self.in_block.setPlainText(DEFAULT_BLOCK))
        foot.addWidget(reset)
        foot.addStretch(1)
        cancel = button("إلغاء", "ghost")
        cancel.clicked.connect(self.reject)
        ok = button("حفظ", "primary")
        ok.clicked.connect(self.accept)
        foot.addWidget(cancel)
        foot.addWidget(ok)
        lay.addLayout(foot)

    def apply(self) -> None:
        text = self.in_block.toPlainText().strip("\n")
        self.src.block = "" if text.strip() == DEFAULT_BLOCK.strip() else text
        self.src.append_block = self.chk.isChecked()


class SettingsPage(QWidget):
    def __init__(self, settings: Settings, worker, on_saved, on_check, store=None,
                 on_update_check=None, on_update_restart=None, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.worker = worker
        self.store = store
        self.on_saved = on_saved
        self.on_check = on_check
        self.on_update_check = on_update_check
        self.on_update_restart = on_update_restart
        self.setLayoutDirection(Qt.RightToLeft)
        self._build()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        root = QVBoxLayout(inner)
        root.setContentsMargins(0, 2, 10, 8)
        root.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(h1("الإعدادات"))
        head.addStretch(1)
        self.btn_check = button("فحص الإعداد", "primary")
        self.btn_check.clicked.connect(lambda: self.on_check())
        head.addWidget(self.btn_check)
        root.addLayout(head)

        # -- البوت
        c1 = card(shadow=False)
        v1 = QVBoxLayout(c1)
        v1.setContentsMargins(16, 14, 16, 14)
        v1.setSpacing(8)
        v1.addWidget(h2("بوت تليكرام"))
        v1.addWidget(muted(
            "التوكن من @BotFather (/mybots ← بوتك ← API Token). "
            "يبقى على هذا الجهاز فقط، وما ينكتب بأي رسالة أو سجل."
        ))
        row = QHBoxLayout()
        self.in_token = QLineEdit(self.settings.bot_token)
        self.in_token.setEchoMode(QLineEdit.Password)
        self.in_token.setPlaceholderText("123456789:AAE…")
        self.in_token.setLayoutDirection(Qt.LeftToRight)
        row.addWidget(self.in_token, 1)
        b_show = button("إظهار", "ghost")
        b_show.setCheckable(True)
        b_show.toggled.connect(
            lambda v: self.in_token.setEchoMode(QLineEdit.Normal if v else QLineEdit.Password)
        )
        row.addWidget(b_show, 0)
        v1.addLayout(row)
        self.lbl_bot = muted("")
        v1.addWidget(self.lbl_bot)
        root.addWidget(c1)

        # -- القناة
        c2 = card(shadow=False)
        v2 = QVBoxLayout(c2)
        v2.setContentsMargins(16, 14, 16, 14)
        v2.setSpacing(8)
        v2.addWidget(h2("قناة النشر"))
        v2.addWidget(muted(
            "معرّف القناة أو @اسمها. البوت لازم يكون أدمن بيها وصلاحية «نشر المنشورات»."
        ))
        row2 = QHBoxLayout()
        self.in_channel = QLineEdit(self.settings.target_channel)
        self.in_channel.setPlaceholderText("@m_almultaqa")
        self.in_channel.setLayoutDirection(Qt.LeftToRight)
        row2.addWidget(self.in_channel, 1)
        v2.addLayout(row2)
        self.lbl_channel = muted("")
        v2.addWidget(self.lbl_channel)
        root.addWidget(c2)

        # -- بيانات المكتبة
        c3 = card(shadow=False)
        v3 = QVBoxLayout(c3)
        v3.setContentsMargins(16, 14, 16, 14)
        v3.setSpacing(8)
        v3.addWidget(h2("بيانات المكتبة"))
        v3.addWidget(muted("تنكتب بالنص بدل الفراغات اللي يخليها مرمزان."))
        f3 = QFormLayout()
        f3.setSpacing(8)
        self.in_handle = QLineEdit(self.settings.handle or DEFAULT_HANDLE)
        self.in_handle.setLayoutDirection(Qt.LeftToRight)
        self.in_wa = QLineEdit(self.settings.whatsapp or DEFAULT_WHATSAPP)
        self.in_wa.setLayoutDirection(Qt.LeftToRight)
        f3.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        f3.addRow(muted("معرّف تليكرام"), self.in_handle)
        f3.addRow(muted("رقم واتساب"), self.in_wa)
        v3.addLayout(f3)
        root.addWidget(c3)

        # -- المصادر
        c4 = card(shadow=False)
        self.src_lay = QVBoxLayout(c4)
        self.src_lay.setContentsMargins(16, 14, 16, 14)
        self.src_lay.setSpacing(8)
        self.src_lay.addWidget(h2("حسابات المصادر"))
        self.src_lay.addWidget(muted("المحادثات اللي ينتبه لها البوت. الافتراضي حساب مرمزان التجاري."))
        self._rebuild_sources()
        root.addWidget(c4)

        # -- حد النشر لكل مصدر
        c8 = card(shadow=False)
        self.limit_lay = QVBoxLayout(c8)
        self.limit_lay.setContentsMargins(16, 14, 16, 14)
        self.limit_lay.setSpacing(8)
        self.limit_lay.addWidget(h2("حد النشر لكل مصدر"))
        self.limit_lay.addWidget(muted(
            "كم منشور ينشر من هذا الحساب باليوم أو بالشهر. اللي يزيد عن الحد ينتظر دوره "
            "ولا ينرمى — وبطاقته تكتب سبب الانتظار. ٠ = بلا حد."
        ))
        root.addWidget(c8)
        self.limit_widgets = {}
        self._rebuild_limits()

        # -- الشبكة / البروكسي
        c7 = card(shadow=False)
        v7 = QVBoxLayout(c7)
        v7.setContentsMargins(16, 14, 16, 14)
        v7.setSpacing(8)
        head7 = QHBoxLayout()
        head7.addWidget(h2("الشبكة (البروكسي)"))
        head7.addStretch(1)
        self.btn_net = button("اختبار الاتصال", "ghost")
        self.btn_net.clicked.connect(self._test_net)
        head7.addWidget(self.btn_net)
        v7.addLayout(head7)
        v7.addWidget(muted(
            "إذا النت على جهازك يمرّ من بروكسي، البرنامج لازم يعرف. «تلقائي» ياخذ إعدادات ويندوز، "
            "و«يدوي» تكتب العنوان بنفسك (مثل 192.168.1.10:8080)."
        ))
        f8 = QFormLayout()
        f8.setSpacing(8)
        self.in_api_base = QLineEdit(self.settings.api_base)
        self.in_api_base.setPlaceholderText("اتركه فاضي — الوسيط مضبوط داخل النسخة")
        self.in_api_base.setLayoutDirection(Qt.LeftToRight)
        f8.addRow(muted("عنوان الوسيط (اختياري)"), self.in_api_base)
        v7.addLayout(f8)
        self.lbl_api_base = muted("")
        self.lbl_api_base.setWordWrap(True)
        self.lbl_api_base.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v7.addWidget(self.lbl_api_base)
        v7.addWidget(muted(
            "خليها فاضية. النسخة تجي بعنوان الوسيط جاهز (Cloudflare Worker) لأن تليكرام محجوب "
            "مباشرة من العراق. اكتب شي هنا بس إذا انطلب منك عنوان جديد، ولازم يبدأ بـ https"
        ))
        rowm = QHBoxLayout()
        self.cmb_mode = QComboBox()
        for label, value in (("تلقائي من ويندوز", "auto"), ("بلا بروكسي (مباشر)", "direct"),
                             ("يدوي", "manual")):
            self.cmb_mode.addItem(label, value)
        idx = max(0, self.cmb_mode.findData(self.settings.proxy_mode))
        self.cmb_mode.setCurrentIndex(idx)
        self.cmb_mode.currentIndexChanged.connect(self._sync_proxy_fields)
        self._sync_api_base()
        rowm.addWidget(self.cmb_mode, 1)
        v7.addLayout(rowm)
        f7 = QFormLayout()
        f7.setSpacing(8)
        self.in_proxy = QLineEdit(self.settings.proxy_url)
        self.in_proxy.setPlaceholderText("192.168.1.10:8080")
        self.in_proxy.setLayoutDirection(Qt.LeftToRight)
        self.in_proxy_user = QLineEdit(self.settings.proxy_user)
        self.in_proxy_user.setLayoutDirection(Qt.LeftToRight)
        self.in_proxy_pass = QLineEdit(self.settings.proxy_pass)
        self.in_proxy_pass.setEchoMode(QLineEdit.Password)
        self.in_proxy_pass.setLayoutDirection(Qt.LeftToRight)
        f7.addRow(muted("عنوان البروكسي"), self.in_proxy)
        f7.addRow(muted("اسم المستخدم (اختياري)"), self.in_proxy_user)
        f7.addRow(muted("كلمة السر (اختياري)"), self.in_proxy_pass)
        v7.addLayout(f7)
        self.lbl_net = muted("")
        self.lbl_net.setWordWrap(True)
        v7.addWidget(self.lbl_net)
        root.addWidget(c7)

        # -- محادثات شافها البوت
        c6 = card(shadow=False)
        v6 = QVBoxLayout(c6)
        v6.setContentsMargins(16, 14, 16, 14)
        v6.setSpacing(8)
        head6 = QHBoxLayout()
        head6.addWidget(h2("محادثات شافها البوت"))
        head6.addStretch(1)
        b_ref = button("تحديث", "ghost")
        b_ref.clicked.connect(self._rebuild_seen)
        head6.addWidget(b_ref)
        v6.addLayout(head6)
        v6.addWidget(muted(
            "كل حساب يجي منّه منشور ينكتب هنا. إذا شفت حساب مو مسجّل كمصدر، اضغط «أضف» حتى "
            "ينحسب منشوراته — منشورات أبواب مثلاً."
        ))
        self.seen_lay = QVBoxLayout()
        self.seen_lay.setSpacing(6)
        v6.addLayout(self.seen_lay)
        root.addWidget(c6)

        # -- خيارات
        c5 = card(shadow=False)
        v5 = QVBoxLayout(c5)
        v5.setContentsMargins(16, 14, 16, 14)
        v5.setSpacing(10)
        r1 = QHBoxLayout()
        t1 = muted("النشر التلقائي — ينشر لحاله بلا ما تشوف المنشور")
        t1.setWordWrap(True)
        r1.addWidget(t1, 1)
        self.sw_auto = ToggleSwitch(self.settings.auto_publish)
        r1.addWidget(self.sw_auto, 0, Qt.AlignTop)
        v5.addLayout(r1)
        r1b = QHBoxLayout()
        t1b = muted("منشورات بلا صورة (نص بس) تنشر تلقائياً مثل غيرها")
        t1b.setWordWrap(True)
        r1b.addWidget(t1b, 1)
        self.sw_text_only = ToggleSwitch(bool(getattr(self.settings, "text_only_auto", True)))
        r1b.addWidget(self.sw_text_only, 0, Qt.AlignTop)
        v5.addLayout(r1b)
        v5.addWidget(muted(
            "منشورات أبواب كثير منها نص بلا صورة. إذا طفّيتها، أي منشور بلا صورة ينتظر ضغطتك. "
            "المنشور اللي نصه ناقص أو بلوكه فاضي يبقى ينتظر تدقيقك على كل حال."
        ))
        r3 = QHBoxLayout()
        t3 = muted("تأخير النشر (دقايق) — فرصة تراجع المنشور أو تلغيه قبل ما ينشر")
        t3.setWordWrap(True)
        r3.addWidget(t3, 1)
        self.spin_delay = QSpinBox()
        self.spin_delay.setRange(0, 1440)
        self.spin_delay.setValue(int(self.settings.delay_minutes()))
        self.spin_delay.setAlignment(Qt.AlignCenter)
        self.spin_delay.setFixedWidth(130)
        r3.addWidget(self.spin_delay, 0, Qt.AlignTop)
        v5.addLayout(r3)
        v5.addWidget(muted(
            "٠ = ينشر فوراً (نفس قبل). خليها ١٠ مثلاً حتى تلحق تشوف المنشور، تعدّله أو تلغيه، "
            "وبعدها ينشر لحاله. التأخير يشتغل بس والنشر التلقائي مفعّل."
        ))
        r4 = QHBoxLayout()
        t4 = muted("الفترة بين المنشورات (دقايق) — كل منشور ينتظر دوره، ما ينزلون ورا بعض")
        t4.setWordWrap(True)
        r4.addWidget(t4, 1)
        self.spin_interval = QSpinBox()
        self.spin_interval.setRange(0, 1440)
        self.spin_interval.setSingleStep(15)
        self.spin_interval.setValue(int(self.settings.interval_minutes()))
        self.spin_interval.setAlignment(Qt.AlignCenter)
        self.spin_interval.setFixedWidth(130)
        self.spin_interval.valueChanged.connect(self._sync_interval_hint)
        r4.addWidget(self.spin_interval, 0, Qt.AlignTop)
        v5.addLayout(r4)
        self.lbl_interval = muted("")
        v5.addWidget(self.lbl_interval)
        v5.addWidget(muted(
            "١٢٠ = منشور كل ساعتين (الافتراضي). العدّ يكمّل بعد ما تسكّر البرنامج، وما ينشر "
            "منشور قبل ما يخلص دوره وقبل ما يخلص «تأخير النشر». ٠ = بلا فاصل."
        ))
        v5.addWidget(Separator())
        v5.addWidget(h2("يشتغل مع الويندوز — تلقائي دايماً"))
        v5.addWidget(muted(
            "يفتح لحاله أول ما تشتغل الحاسبة، بالخلفية بلا نافذة وبلا شريط أوامر، ويكمل "
            "شغله من صينية النظام. ما تحتاج تسوّي شي: المفتاح ينكتب ويتصلّح لحاله بكل "
            "تشغيل وبعد كل تحديث، وإذا انتقل ملف البرنامج لمكان ثاني يتحدّث لحاله."
        ))
        self.lbl_start = muted("")
        self.lbl_start.setWordWrap(True)
        v5.addWidget(self.lbl_start)
        self._sync_start()
        root.addWidget(c5)

        root.addWidget(Separator())
        up = QHBoxLayout()
        self.lbl_update = muted("")
        self.lbl_update.setWordWrap(True)
        up.addWidget(self.lbl_update, 1)
        self.btn_restart = button("أعد التشغيل للتحديث", "primary")
        self.btn_restart.hide()
        self.btn_restart.clicked.connect(
            lambda: self.on_update_restart() if self.on_update_restart else None)
        up.addWidget(self.btn_restart, 0)
        self.btn_update = button("فحص التحديثات", "ghost")
        self.btn_update.clicked.connect(
            lambda: self.on_update_check() if self.on_update_check else None)
        up.addWidget(self.btn_update, 0)
        root.addLayout(up)
        foot = QHBoxLayout()
        ver = muted(APP_TITLE + " " + APP_VERSION)
        foot.addWidget(ver)
        foot.addStretch(1)
        self.btn_save = button("حفظ الإعدادات", "primary")
        self.btn_save.clicked.connect(self._save)
        foot.addWidget(self.btn_save)
        root.addLayout(foot)
        root.addStretch(1)
        self._sync_proxy_fields()
        self._sync_interval_hint()
        self._rebuild_seen()

    # ------------------------------------------------------------------
    def _rebuild_sources(self) -> None:
        while self.src_lay.count() > 2:
            item = self.src_lay.takeAt(2)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        for src in list(self.settings.sources):
            row = QWidget()
            row.setProperty("role", "row")
            row.setStyleSheet("background: transparent;")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(8)
            name = QLabel("@" + src.key.lstrip("@"))
            name.setStyleSheet("font-weight:bold; background: transparent;")
            name.setAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
            rl.addWidget(name, 1)
            sw = ToggleSwitch(src.enabled)
            sw.toggled.connect(lambda v, s=src: setattr(s, "enabled", v))
            rl.addWidget(sw, 0)
            blk = button("البلوك", "ghost")
            blk.setFixedWidth(70)
            blk.setToolTip("نص التعريف اللي ينضاف بنهاية منشورات هذا المصدر")
            blk.clicked.connect(lambda _=0, s=src: self._edit_block(s))
            rl.addWidget(blk, 0)
            rm = button("حذف", "ghost")
            rm.setFixedWidth(62)
            rm.clicked.connect(lambda _=0, s=src: self._remove_source(s))
            rl.addWidget(rm, 0)
            self.src_lay.addWidget(row)
        add = QWidget()
        add.setProperty("role", "row")
        add.setStyleSheet("background: transparent;")
        al = QHBoxLayout(add)
        al.setContentsMargins(0, 4, 0, 0)
        al.setSpacing(8)
        self.in_new_source = QLineEdit()
        self.in_new_source.setPlaceholderText("@Mirmaz_Commercial")
        self.in_new_source.setLayoutDirection(Qt.LeftToRight)
        al.addWidget(self.in_new_source, 1)
        b = button("إضافة", "primary")
        b.setFixedWidth(80)
        b.clicked.connect(self._add_source)
        al.addWidget(b, 0)
        self.src_lay.addWidget(add)

    def _add_source(self) -> None:
        key = self.in_new_source.text().strip()
        if not key:
            return
        if not key.startswith("@") and not key.lstrip("-").isdigit():
            key = "@" + key.lstrip("@")
        if any(s.key.lower() == key.lower() for s in self.settings.sources):
            self.in_new_source.clear()
            return
        back = self.settings.remembered(key)
        self.settings.add_source(key)
        self.in_new_source.clear()
        self._rebuild_sources()
        self._rebuild_limits()
        if back:
            self.lbl_net.setText("رجّعنا @%s ببلوكه ومعرّفه وحدّه مثل ما كان." % key.lstrip("@"))

    def _sync_interval_hint(self, *_a) -> None:
        """يوضّح الفاصل بالساعات إذا كان أكبر من ٦٠ دقيقة."""
        m = int(self.spin_interval.value())
        if not m:
            self.lbl_interval.setText("بلا فاصل — المنشورات تنزل ورا بعض.")
            return
        if m < 60:
            self.lbl_interval.setText("يعني منشور كل %d دقيقة." % m)
            return
        h, rest = divmod(m, 60)
        if not rest:
            self.lbl_interval.setText("يعني منشور كل %d ساعة." % h)
        else:
            self.lbl_interval.setText("يعني منشور كل %d ساعة و%d دقيقة." % (h, rest))

    def _rebuild_limits(self) -> None:
        """صف لكل مصدر: الحد + المدة (يوم/شهر)."""
        lay = getattr(self, "limit_lay", None)
        if lay is None:
            return
        while lay.count() > 2:
            item = lay.takeAt(2)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self.limit_widgets = {}
        if not self.settings.sources:
            lay.addWidget(muted("ماكو مصادر بعد — أضف مصدر من فوق."))
            return
        for src in list(self.settings.sources):
            row = QWidget()
            row.setProperty("role", "row")
            row.setStyleSheet("background: transparent;")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(8)
            name = QLabel("@" + src.key.lstrip("@"))
            name.setStyleSheet("font-weight:bold; background: transparent;")
            name.setAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
            rl.addWidget(name, 1)
            spin = QSpinBox()
            spin.setRange(0, 999)
            spin.setValue(src.limit())
            spin.setFixedWidth(90)
            spin.setAlignment(Qt.AlignCenter)
            spin.setToolTip("أقصى عدد منشورات — ٠ يعني بلا حد")
            rl.addWidget(spin, 0)
            cmb = QComboBox()
            cmb.addItem("باليوم", "day")
            cmb.addItem("بالشهر", "month")
            cmb.setCurrentIndex(max(0, cmb.findData(src.period())))
            cmb.setFixedWidth(110)
            rl.addWidget(cmb, 0)
            lay.addWidget(row)
            self.limit_widgets[src.key] = (spin, cmb)

    # -- التشغيل مع الويندوز ---------------------------------------------
    def _sync_start(self) -> None:
        """يكتب حالة «يشتغل مع الويندوز» بجملة واضحة (ومسار الملف المسجّل)."""
        lbl = getattr(self, "lbl_start", None)
        if lbl is None:
            return
        st = autostart.status(self.settings)
        text = st["text"]
        if st["supported"] and not st["healthy"]:
            text += "\nاضغط «حفظ الإعدادات» أو أعد فتح البرنامج — يتصلّح لحاله."
        lbl.setText(text)

    # -- البروكسي ---------------------------------------------------------
    def _sync_proxy_fields(self) -> None:
        manual = self.cmb_mode.currentData() == "manual"
        for w in (self.in_proxy, self.in_proxy_user, self.in_proxy_pass):
            w.setEnabled(manual)

    def _sync_api_base(self) -> None:
        """يكتب العنوان الفعلي اللي البرنامج يكلّم بيه تليكرام."""
        lbl = getattr(self, "lbl_api_base", None)
        if lbl is None:
            return
        lbl.setText("يتصل بـ: %s" % self.settings.api_base_clean())

    def _test_net(self) -> None:
        self.btn_net.setEnabled(False)
        self.lbl_net.setText("جاري الاختبار… (تليكرام، بروكسي ويندوز، والمباشر)")
        self.worker.test_connection()

    def on_net(self, result: dict) -> None:
        self.btn_net.setEnabled(True)
        lines = []
        for row in result.get("rows") or []:
            lines.append("%s: %s" % (row.get("label"), row.get("text")))
        if result.get("pac"):
            lines.append("ملاحظة: ويندوز يستعمل سكربت بروكسي (PAC): %s — اكتب عنوان البروكسي يدوياً."
                         % result["pac"])
        if result.get("base") and result.get("base") != "https://api.telegram.org":
            lines.append("العنوان المستعمل: %s" % result["base"])
        if result.get("ok"):
            head = "أفضل مسار: %s ✓" % result.get("best")
        else:
            head = "ما نجح أي مسار — شوف السبب تحت."
        self.lbl_net.setText(head + ("\n" + "\n".join(lines) if lines else ""))

    # -- المحادثات اللي شافها البوت --------------------------------------
    def _rebuild_seen(self) -> None:
        while self.seen_lay.count():
            item = self.seen_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        rows = self.store.seen_chats() if self.store is not None else []
        if not rows:
            self.seen_lay.addWidget(muted("بعد شي — أول ما يجي منشور راح يظهر الحساب هنا."))
            return
        known = {s.key.strip().lstrip("@").lower() for s in self.settings.sources}
        for row in rows:
            w = QWidget()
            w.setProperty("role", "row")
            w.setStyleSheet("background: transparent;")
            rl = QHBoxLayout(w)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(8)
            user = (row.get("username") or "").strip()
            title = row.get("name") or user or str(row.get("chat_id"))
            lbl = QLabel("%s%s" % (title, ("  ·  @" + user) if user else ""))
            lbl.setStyleSheet("font-weight:bold; background: transparent;")
            lbl.setAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
            rl.addWidget(lbl, 1)
            cnt = muted("%d منشور · %s" % (int(row.get("msg_count") or 0),
                                          (row.get("last_seen") or "")[:16]))
            rl.addWidget(cnt, 0)
            key = user or str(row.get("chat_id"))
            if key.lower() in known or str(row.get("chat_id")) in known:
                ok = muted("مسجّل ✓")
                ok.setStyleSheet("color:%s;" % C["ok"])
                rl.addWidget(ok, 0)
            else:
                add = button("أضف كمصدر", "primary")
                add.setFixedWidth(110)
                add.clicked.connect(lambda _=0, k=key, n=title: self._add_seen(k, n))
                rl.addWidget(add, 0)
            self.seen_lay.addWidget(w)

    def _add_seen(self, key: str, name: str) -> None:
        if not key:
            return
        k = key if (key.startswith("@") or key.lstrip("-").isdigit()) else "@" + key
        if not any(s.key.lower() == k.lower() for s in self.settings.sources):
            self.settings.add_source(k, name)
            self.settings.save()
        self._rebuild_sources()
        self._rebuild_limits()
        self._rebuild_seen()
        self.on_saved()

    def _edit_block(self, src: Source) -> None:
        dlg = BlockDialog(src, self)
        if dlg.exec():
            dlg.apply()

    def _remove_source(self, src: Source) -> None:
        if len(self.settings.sources) <= 1:
            return
        keep = bool(src.block.strip()) or bool(src.handle.strip()) or bool(src.whatsapp.strip())
        extra = "\n\nبلوكه ومعرّفه محفوظين — إذا رجّعته يرجع مثل ما كان." if keep else \
                "\n\nإذا رجّعته يرجع بنفس الإعدادات."
        ok = QMessageBox.question(
            self, "حذف مصدر",
            "أحذف @%s من حسابات المصادر؟%s" % (src.key.lstrip("@"), extra),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if ok != QMessageBox.Yes:
            return
        if not self.settings.remove_source(src):
            return
        self._rebuild_sources()
        self._rebuild_limits()
        self.lbl_net.setText("انحذف @%s — محفوظ إذا حبيت ترجّعه." % src.key.lstrip("@"))

    # ------------------------------------------------------------------
    def set_check(self, result: dict) -> None:
        token = result.get("token") or {}
        conn = result.get("connection") or {}
        chan = result.get("channel") or {}
        self.lbl_bot.setText((token.get("text") or "—") + "  ·  " + (conn.get("text") or "—"))
        self.lbl_channel.setText(chan.get("text") or "—")
        for lbl, item in ((self.lbl_bot, token), (self.lbl_channel, chan)):
            ok = bool(item.get("ok"))
            lbl.setStyleSheet("color:%s;" % (C["ok"] if ok else C["warn"]))

    def set_update(self, text: str, can_restart: bool = False) -> None:
        """جملة حالة التحديث، وزر «أعد التشغيل» إذا صارت نسخة جاهزة."""
        try:
            self.lbl_update.setText(text or "")
            self.btn_restart.setVisible(bool(can_restart))
        except RuntimeError:
            pass        # الصفحة انبنيت من جديد

    def _save(self) -> None:
        s = self.settings
        s.bot_token = self.in_token.text().strip()
        s.target_channel = self.in_channel.text().strip()
        s.handle = self.in_handle.text().strip() or DEFAULT_HANDLE
        s.whatsapp = self.in_wa.text().strip() or DEFAULT_WHATSAPP
        base = self.in_api_base.text().strip().rstrip("/")
        if base and not base.lower().startswith("https://"):
            self.lbl_net.setText("⚠ عنوان API لازم يبدأ بـ https:// — ما انحفظ شي.")
            return
        s.api_base = base
        s.proxy_mode = self.cmb_mode.currentData() or "auto"
        s.proxy_url = self.in_proxy.text().strip()
        s.proxy_user = self.in_proxy_user.text().strip()
        s.proxy_pass = self.in_proxy_pass.text()
        s.auto_publish = self.sw_auto.isChecked()
        s.text_only_auto = self.sw_text_only.isChecked()
        s.publish_delay = int(self.spin_delay.value())
        s.publish_interval = int(self.spin_interval.value())
        for key, (spin, cmb) in getattr(self, "limit_widgets", {}).items():
            for src in s.sources:
                if src.key == key:
                    src.limit_count = int(spin.value())
                    src.limit_period = cmb.currentData() or "day"
        s.autostart = True          # تلقائي دايماً — ماكو خيار يدوي
        if not s.sources:
            s.sources = [Source(key=DEFAULT_SOURCE)]
        s.save()
        # نطبّق «يشتغل مع الويندوز» فوراً — مو بس نكتبه بالإعدادات
        if autostart.is_supported():
            autostart.refresh(s)
        self._sync_start()
        self._sync_api_base()
        self.on_saved()
