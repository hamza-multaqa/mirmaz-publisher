// وسيط تليكرام لناشر الملتقى — يمرّر طلبات Bot API حتى يوصل البرنامج من العراق.
//
// البرنامج يكلّم:  https://<worker>/<SECRET>/bot<token>/<method>
// والـWorker يمرّرها: https://api.telegram.org/bot<token>/<method>
// والملفات:        /<SECRET>/file/bot<token>/<path>  ->  /file/bot<token>/<path>
//
// ما ينحسب وقت الانتظار (long poll) على Cloudflare، خلاف Netlify اللي كان يحسب
// مدة التشغيل ويموت بعد ٤ أيام.
const SECRET = "9e1f82830e24df879b49163f349db9e9e9c9dad8";
const UPSTREAM = "https://api.telegram.org";

export default {
  async fetch(request) {
    const url = new URL(request.url);
    const prefix = "/" + SECRET;
    if (url.pathname !== prefix && !url.pathname.startsWith(prefix + "/")) {
      return new Response("not found", { status: 404 });
    }
    const rest = url.pathname.slice(prefix.length) || "/";
    const target = UPSTREAM + rest + url.search;

    const headers = new Headers();
    for (const [key, value] of request.headers) {
      const k = key.toLowerCase();
      if (k === "host" || k === "content-length" || k === "cf-connecting-ip"
          || k === "cf-ray" || k === "x-forwarded-proto") continue;
      headers.set(key, value);
    }
    const init = { method: request.method, headers, redirect: "follow" };
    if (request.method !== "GET" && request.method !== "HEAD") {
      init.body = request.body;
      init.duplex = "half";
    }
    return fetch(target, init);
  },
};
