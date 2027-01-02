# وسيط تليكرام (Cloudflare Worker)

تليكرام محجوب مباشرة من العراق، فالناشر يمرّر كل طلبات Bot API من هنا.

## ليش تغيّر

الوسيط الأول كان على Netlify. الخطة المجانية تحسب **مدة تشغيل الدوال**: البرنامج
يسأل تليكرام بـlong poll، فالدالة تبقى شغّالة ٢٤ ساعة باليوم = ٧٢٠ ساعة بالشهر،
والحد ١٠٠ ساعة. النتيجة: `503 usage_exceeded` بعد ~٤ أيام.

Cloudflare Workers ما يحسب وقت الانتظار، والخطة المجانية ١٠٠ ألف طلب باليوم
(البرنامج صار يسأل كل ٢٥ ثانية ≈ ٣٤٠٠ طلب باليوم).

## النشر

1. Workers & Pages → Create → Worker.
2. الصق محتوى `cloudflare-worker.js` واضغط Deploy.
3. العنوان: `https://<worker>.<account>.workers.dev/<SECRET>` — وهو نفسه اللي
   ينكتب بـ`app/relay.py` (`RELAY_BASE`).

المنشور هسة: `https://multaqa-relay.hamza94wee.workers.dev/9e1f82830e24df879b49163f349db9e9e9c9dad8`
(حساب Cloudflare على hamza94wee@gmail.com، واسم السكربت `multaqa-relay`).

## الفحص

```
curl -s "https://<worker>/<SECRET>/bot123:fake/getMe"
```
لازم يرجع JSON من تليكرام (`{"ok":false,"error_code":404,...}`) — يعني الوسيط
واصل، والخطأ من التوكن الوهمي مو من الوسيط.
