# ناشر الملتقى — Multaqa Publisher

برنامج ويندوز صغير (Python + PySide6 + Telethon) ياخذ منشورات @Mirmaz_Commercial
(صورة + كابشن)، يكمّل معرّف تليكرام ورقم واتساب المكتبة، وينشرها بقناة «مكتبة الملتقى / الموصلي».

## التشغيل للتطوير
```
python -m pip install -r requirements.txt
python run.py
```

## بناء الـ exe (على ويندوز)
```
build_exe.bat
```
أو يدوي:
```
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean mirmaz_publisher.spec
```
الناتج: `dist\MultaqaPublisher.exe`

## البنية
- `app/caption.py` — تعديل النص بشكل جراحي (بس قيمتي المعرّف والرقم)، مع تصحيح مواقع الإيموجي/التهشير (entities).
- `app/telegram_worker.py` — اتصال Telethon بخيط منفصل، مراقبة المصادر، النشر، اختبار آخر منشور.
- `app/store.py` — sqlite: سجل المنشورات + منع التكرار (dedupe) على message id.
- `app/config.py` — الإعدادات: المصادر (قائمة)، القناة، المعرّف، الرقم.
- `app/ui/` — الواجهة (RTL، ألوان المكتبة).
- `tests/test_caption.py` — 14 اختبار للنص.

## الوجهة
- الافتراضي «أرسلها إليّ»: المنشور الجاهز يوصل للمستخدم نفسه (الرسائل المحفوظة)، والقناة ما تنلمس.
- «القناة» تنختار يدوياً من الشاشة الرئيسية أو الإعدادات.

## الأمان
- الوضع اليدوي افتراضيًا: ما ينشر شي بدون ضغطة.
- قبل الإرسال يتسجّل "sending" — وإذا انقطع النت ما يعيد المحاولة لحاله (يتحوّل "غير معروف").
- منع التكرار على message id: نفس الرسالة ما تنشر مرتين.
