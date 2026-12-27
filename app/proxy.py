# -*- coding: utf-8 -*-
"""البروكسي: نلقاه من ويندوز أو من الإعدادات، ونستعمله بكل نداءات تليكرام.

كثير أجهزة ويندوز تطلع للنت عن طريق بروكسي (أو PAC) مسجّل بإعدادات الإنترنت،
وبايثون ما يستعمله لحاله إلا إذا كان مكتوب بمتغيّرات البيئة. هذي الوحدة تقرأ
إعدادات ويندوز نفسها، وتبني opener يمرّ منه كل شي: getMe وgetUpdates وتنزيل الصور.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Dict, List, Tuple
from urllib.error import HTTPError
from urllib.parse import unquote, urlparse
from urllib.request import (HTTPBasicAuthHandler, ProxyBasicAuthHandler, ProxyHandler,
                            Request, build_opener)
from urllib.request import HTTPPasswordMgrWithDefaultRealm

log = logging.getLogger("mirmaz.proxy")

REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"


@dataclass
class ProxyConfig:
    url: str = ""              # "" يعني اتصال مباشر
    username: str = ""
    password: str = ""

    def label(self) -> str:
        if not self.url:
            return "مباشر"
        host = urlparse(self.url).netloc or self.url
        return "بروكسي " + host


def _clean_host(value: str) -> str:
    v = (value or "").strip()
    if not v:
        return ""
    if "://" not in v:
        v = "http://" + v
    p = urlparse(v)
    host = p.hostname or ""
    if not host:
        return ""
    port = p.port or 8080
    return "http://%s:%d" % (host, port)


def parse(value: str, username: str = "", password: str = "") -> ProxyConfig:
    """يقبل host:port أو http://host:port أو user:pass@host:port."""
    v = (value or "").strip()
    if not v:
        return ProxyConfig()
    if "://" not in v:
        v = "http://" + v
    p = urlparse(v)
    user = unquote(p.username or "") or (username or "")
    pw = unquote(p.password or "") or (password or "")
    host = _clean_host(v)
    if not host:
        return ProxyConfig()
    return ProxyConfig(url=host, username=user, password=pw)


def _registry_values() -> Dict[str, str]:
    try:
        import winreg  # noqa: PLC0415
    except Exception:
        return {}
    out: Dict[str, str] = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH) as key:
            for name in ("ProxyEnable", "ProxyServer", "ProxyOverride", "AutoConfigURL"):
                try:
                    value, _kind = winreg.QueryValueEx(key, name)
                    out[name] = str(value)
                except OSError:
                    continue
    except Exception:
        return {}
    return out


def _from_server_field(server: str) -> str:
    """قيمة ProxyServer ممكن تكون host:port أو http=host:port;https=host:port."""
    server = (server or "").strip()
    if not server:
        return ""
    if "=" not in server:
        return _clean_host(server)
    parts = {}
    for chunk in server.split(";"):
        if "=" in chunk:
            scheme, addr = chunk.split("=", 1)
            parts[scheme.strip().lower()] = addr.strip()
    for scheme in ("https", "http"):
        if parts.get(scheme):
            return _clean_host(parts[scheme])
    return _clean_host(next(iter(parts.values()), ""))


def env_proxy() -> str:
    for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        value = os.environ.get(name)
        if value:
            return _clean_host(value)
    return ""


def system_proxy() -> str:
    """بروكسي ويندوز من الريجستري، وإذا ماكو نجرّب متغيّرات البيئة."""
    reg = _registry_values()
    enabled = str(reg.get("ProxyEnable", "0")).strip()
    if enabled in ("1", "True", "true") and reg.get("ProxyServer"):
        found = _from_server_field(reg.get("ProxyServer", ""))
        if found:
            return found
    return env_proxy()


def pac_url() -> str:
    """إذا الجهاز يستعمل PAC (سكربت بروكسي) — بايثون ما يقدر يقراه لحاله."""
    reg = _registry_values()
    url = (reg.get("AutoConfigURL") or "").strip()
    if url:
        return url
    return os.environ.get("AUTO_PROXY_URL", "").strip()


def describe() -> Dict[str, str]:
    reg = _registry_values()
    return {
        "proxy": system_proxy(),
        "pac": pac_url(),
        "source": "registry" if reg.get("ProxyServer") else ("env" if env_proxy() else "none"),
    }


def opener(config: ProxyConfig):
    """opener يمرّ من البروكسي المطلوب، أو مباشر بلا بروكسي."""
    handlers: List[object] = []
    if config and config.url:
        handlers.append(ProxyHandler({"http": config.url, "https": config.url}))
        if config.username:
            mgr = HTTPPasswordMgrWithDefaultRealm()
            mgr.add_password(None, config.url, config.username, config.password)
            handlers.append(ProxyBasicAuthHandler(mgr))
            handlers.append(HTTPBasicAuthHandler(mgr))
    else:
        handlers.append(ProxyHandler({}))     # مباشر: نتجاهل بروكسي البيئة
    return build_opener(*handlers)


PROBE_URL = "https://api.telegram.org"


def probe(config: ProxyConfig, timeout: int = 8, url: str = PROBE_URL) -> Tuple[bool, str, str]:
    """يجرّب الوصول لتليكرام عن طريق هذا المسار. يرجع (نجح؟، نوع العطل، تفصيل)."""
    from .netcheck import classify  # noqa: PLC0415

    try:
        req = Request(url, headers={"User-Agent": "MultaqaPublisher"})
        with opener(config).open(req, timeout=timeout) as resp:
            resp.read(64)
        return True, "ok", ""
    except HTTPError as exc:
        if exc.code == 407:
            return False, "proxy_auth", "البروكسي يطلب اسم مستخدم وكلمة سر"
        return True, "ok", ""          # وصل للسيرفر، بس رد HTTP
    except Exception as exc:  # noqa: BLE001
        return False, classify(exc), str(exc)[:200]


def candidates(mode: str, manual: ProxyConfig) -> List[ProxyConfig]:
    """كل المسارات اللي نجرّبها بالاختبار، بالترتيب."""
    out: List[ProxyConfig] = []
    sys_url = system_proxy()
    if mode == "manual" and manual.url:
        out.append(manual)
    if mode != "direct" and sys_url:
        out.append(ProxyConfig(url=sys_url, username=manual.username, password=manual.password))
    out.append(ProxyConfig())          # المباشر دايماً نجرّبه آخر شي
    seen = set()
    uniq: List[ProxyConfig] = []
    for c in out:
        key = (c.url, c.username)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(c)
    return uniq
