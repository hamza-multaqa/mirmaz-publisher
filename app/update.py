# -*- coding: utf-8 -*-
"""تحديث البرنامج نفسه: النسخة الجديدة تنزل من GitHub وتشتغل بلا ما نلمس الـEXE الشغّال.

نفس طريقة تطبيق المكتبة: البرنامج يسأل ملف صغير (update.json) عن آخر نسخة، يقارنها
بالنسخة اللي بيه، ينزّل الـEXE الجديد بمجلد خاص ويبصمه (sha256)، وبعدها يبدّل عليه
بالفتحة الجاية — إحنا ما نكتب على الملف اللي شغّال، فالملف ما ينقفل ولا يفشل التحديث.

كل شي هنا «إذا اشتغل زين»، وإذا ما اشتغل يبقى البرنامج شغّال مثل ما هو: أي فشل يطلع
جملة عربية، وما يترك وراه برنامج نص منزّل.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request

from . import proxy as proxymod
from .paths import app_data_dir

# رابط ملف التحديث. ثابت حتى ما تحتاج أي حاسبة إعداد.
DEFAULT_MANIFEST_URL = (
    "https://github.com/hamza-multaqa/mirmaz-publisher/releases/latest/download/update.json"
)
EXE_NAME = "MultaqaPublisher.exe"

CHECK_TIMEOUT = 20                  # ثواني انتظار ملف التحديث
DOWNLOAD_TIMEOUT = 60               # لكل قراءة والملف ينزل
RETRY_PAUSE = 1.0
CHUNK = 256 * 1024
MAX_BYTES = 400 * 1024 * 1024
USER_AGENT = "MultaqaPublisher-updater"
SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
NAME_RE = re.compile(r"[^0-9A-Za-z._-]+")

# آخر شي ما اشتغل، بجملة وحدة للشاشة. فاضي = ما جرّب أو نجح.
LAST_ERROR = ""


class UpdateError(Exception):
    """جملة عربية تنعرض بالبرنامج."""


# --------------------------------------------------------------- النسخ
def version_tuple(text) -> Tuple[int, ...]:
    """'v1.3.5' و '1.3' يصيرون أرقام، فـ1.10 أحدث من 1.9."""
    parts: List[int] = []
    for piece in str(text or "").strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def is_newer(remote, current) -> bool:
    """صح إذا `remote` أحدث من `current`."""
    first, second = version_tuple(remote), version_tuple(current)
    width = max(len(first), len(second))
    return (first + (0,) * (width - len(first))) > (second + (0,) * (width - len(second)))


def safe_name(text) -> str:
    return NAME_RE.sub("-", str(text or "").strip()) or "new"


# --------------------------------------------------------------- أماكن
def running_exe() -> Optional[Path]:
    """الـEXE الشغّال، أو None إذا إحنا من الكود المصدري."""
    if getattr(sys, "frozen", False):
        try:
            return Path(sys.executable).resolve()
        except Exception:
            return None
    return None


def versions_dir() -> Path:
    folder = app_data_dir() / "versions"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def staged_exe(version) -> Path:
    return versions_dir() / safe_name(version) / EXE_NAME


def log_path() -> Path:
    return app_data_dir() / "update.log"


def note(text: str) -> None:
    """سطر بدفتر التحديث: المكان الوحيد اللي يبين بيه سبب الفشل."""
    try:
        with log_path().open("a", encoding="utf-8") as fh:
            fh.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
    except Exception:
        pass


# --------------------------------------------------------------- ملف التحديث
def parse_manifest(raw) -> Dict:
    """نقبل الملف بس إذا بيه رقم نسخة، رابط https، وبصمة صحيحة."""
    if isinstance(raw, bytes):
        try:
            raw = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise UpdateError("ملف التحديث مو مقروء")
    try:
        data = json.loads(raw)
    except ValueError:
        raise UpdateError("ملف التحديث مو مقروء")
    if not isinstance(data, dict):
        raise UpdateError("ملف التحديث مو مقروء")
    version = str(data.get("version") or "").strip()
    url = str(data.get("url") or "").strip()
    digest = str(data.get("sha256") or "").strip().lower()
    if not version:
        raise UpdateError("ملف التحديث بلا رقم نسخة")
    if not url.lower().startswith("https://"):
        raise UpdateError("رابط التنزيل لازم يبدأ بـ https")
    if not SHA_RE.match(digest):
        raise UpdateError("ملف التحديث بلا بصمة صحيحة")
    try:
        size = int(data.get("size") or 0)
    except (TypeError, ValueError):
        size = 0
    return {
        "version": version,
        "url": url,
        "sha256": digest,
        "size": size,
        "notes": str(data.get("notes") or "").strip(),
    }


def describe(error) -> str:
    """الفشل مع سببه: URLError يخبّي السبب الحقيقي جوّاه."""
    reason = getattr(error, "reason", None)
    if reason is not None and reason is not error:
        return "%s: %s (%s: %s)" % (type(error).__name__, error, type(reason).__name__, reason)
    return "%s: %s" % (type(error).__name__, error)


def connection_sentence(error) -> str:
    """جملة عربية تقول شنو صار فعلاً."""
    text = describe(error).lower()
    if "certificate" in text or "ssl" in text:
        return ("شهادة الأمان مرفوضة — يمكن برنامج حماية يفحص الاتصال، أو تاريخ الحاسبة غلط.")
    if "timed out" in text or "timeout" in text:
        return "الاتصال بطيء وانتهت المدة — جرّب بعد شوي."
    if "name or service" in text or "getaddrinfo" in text or "nodename" in text:
        return "ما لقينا عنوان GitHub — يمكن DNS أو ماكو إنترنت."
    if "tunnel" in text or "proxy" in text or "407" in text:
        return "البروكسي رفض الاتصال بـGitHub."
    return "ما قدرنا نوصل لملف التحديث — التفاصيل بدفتر update.log."


def _opener(config=None):
    return proxymod.opener(config or proxymod.ProxyConfig())


def fetch(url: str, config=None, timeout: int = 0) -> Dict:
    """يقرا ملف التحديث، ويجرّب مرتين قبل ما يستسلم."""
    last = None
    for attempt in (1, 2):
        request = Request(url, headers={"User-Agent": USER_AGENT,
                                        "Cache-Control": "no-cache"})
        try:
            with _opener(config).open(request, timeout=timeout or CHECK_TIMEOUT) as response:
                status = getattr(response, "status", None)
                if status not in (None, 200):
                    note("manifest answered %s: %s" % (status, url))
                    raise UpdateError("رابط التحديث رجّع %s — تأكد إنه صحيح ومفتوح." % status)
                raw = response.read(64 * 1024)
            return parse_manifest(raw)
        except UpdateError:
            raise
        except HTTPError as error:
            note("manifest answered %s: %s" % (error.code, url))
            raise UpdateError("رابط التحديث رجّع %s — تأكد إنه صحيح ومفتوح." % error.code)
        except (URLError, OSError, ValueError) as error:
            last = error
            note("manifest attempt %d failed: %s" % (attempt, describe(error)))
            if attempt == 1:
                time.sleep(RETRY_PAUSE)
    note("manifest unreachable: %s | url=%s" % (describe(last), url))
    raise UpdateError(connection_sentence(last))


# --------------------------------------------------------------- التنزيل
def sha256_file(path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(release: Dict, target: Path, config=None,
             progress: Optional[Callable[[int], None]] = None) -> Path:
    """ينزّل الـEXE جنب اسمه النهائي، يتأكد من البصمة، وبعدها ينقله مكانه.

    التنزيل يصير بملف .part: إذا انقطع الاتصال أو طلعت البصمة غلط، النسخة القديمة
    والتركيب الشغّال يبقون مثل ما هم.
    """
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name("%s.%d.part" % (target.name, os.getpid()))
    last = None
    for attempt in (1, 2):
        digest = hashlib.sha256()
        total = 0
        request = Request(release["url"], headers={"User-Agent": USER_AGENT})
        try:
            with _opener(config).open(request, timeout=DOWNLOAD_TIMEOUT) as response, \
                    part.open("wb") as out:
                expected = (int(response.headers.get("Content-Length") or 0)
                            or int(release.get("size") or 0))
                while True:
                    chunk = response.read(CHUNK)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_BYTES:
                        raise UpdateError("حجم الملف أكبر من المعتاد — توقفنا")
                    digest.update(chunk)
                    out.write(chunk)
                    if progress and expected:
                        progress(min(99, 100 * total // expected))
            if total == 0:
                raise UpdateError("التنزيل رجع فاضي")
            if digest.hexdigest() != release["sha256"]:
                raise UpdateError("الملف المنزّل ما يطابق البصمة — انرفض")
            os.replace(part, target)
            return target
        except UpdateError:
            try:
                part.unlink()
            except OSError:
                pass
            raise
        except (URLError, OSError, ValueError) as error:
            try:
                part.unlink()
            except OSError:
                pass
            last = error
            note("download attempt %d failed: %s" % (attempt, describe(error)))
            if attempt == 1:
                time.sleep(RETRY_PAUSE)
    note("download failed: %s" % describe(last))
    raise UpdateError(connection_sentence(last))


def stage(release: Dict, config=None,
          progress: Optional[Callable[[int], None]] = None) -> Path:
    """ينزّل النسخة الجديدة بمجلدها ويتأكد منها هناك — هذا كل التركيب."""
    target = staged_exe(release["version"])
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and target.stat().st_size > 0 and sha256_file(target) == release["sha256"]:
        note("build %s was already staged" % release["version"])
        return target
    done = download(release, target, config=config, progress=progress)
    note("staged %s at %s" % (release["version"], done))
    return done


def installed_versions() -> List[Tuple[str, Path]]:
    """كل النسخ الموجودة بمجلد versions، الأحدث أول."""
    found: List[Tuple[str, Path]] = []
    try:
        for folder in versions_dir().glob("*"):
            exe = folder / EXE_NAME
            if exe.is_file() and exe.stat().st_size > 0:
                found.append((folder.name, exe))
    except OSError:
        return []
    found.sort(key=lambda item: version_tuple(item[0]), reverse=True)
    return found


def newest_staged(current) -> Optional[Tuple[str, Path]]:
    """أحدث نسخة بالقرص وأحدث فعلاً من الشغّالة."""
    for version, exe in installed_versions():
        if is_newer(version, current):
            return version, exe
    return None


def handoff_if_newer(current, argv=None) -> bool:
    """يفتح أحدث نسخة بالقرص ويخلي البرنامج الحالي يسكّر."""
    global LAST_ERROR
    LAST_ERROR = ""
    if running_exe() is None:
        return False
    args = list(argv if argv is not None else sys.argv)
    if any(str(arg).startswith("--handoff") for arg in args):
        return False
    found = newest_staged(current)
    if not found:
        return False
    version, exe = found
    # نمرّر علامة الإقلاع مع النسخة الجديدة: بدونها النسخة الجديدة تطلّع نافذة
    # على سطح المكتب أول ما يشتغل ويندوز، و«يشتغل مع الويندوز» يخرب بعد التحديث.
    carry = [str(a) for a in args[1:] if str(a).startswith("--boot")]
    try:
        child = subprocess.Popen([str(exe), "--handoff=" + str(current)] + carry,
                                 close_fds=True, cwd=str(Path(exe).parent))
    except OSError as error:
        note("hand-off to %s failed: %s" % (version, error))
        LAST_ERROR = "النسخة %s ما فتحت — بقينا على النسخة الحالية." % version
        return False
    poll = getattr(child, "poll", None)
    if poll is not None:
        deadline = time.time() + 1.5
        while time.time() < deadline:
            code = poll()
            if code is not None:
                note("hand-off to %s exited at once with %s" % (version, code))
                LAST_ERROR = "النسخة %s ما فتحت — بقينا على النسخة الحالية." % version
                return False
            time.sleep(0.1)
    note("handed off to %s from %s" % (version, current))
    return True


def prune_versions(keep: int = 2, running=None) -> None:
    """نخلي أحدث نسختين والنسخة الشغّالة، والباقي ينمسح."""
    folders = installed_versions()
    protected = {name for name, _ in folders[:keep]}
    if running:
        protected.add(Path(running).parent.name)
    # ما نمسح مجلد عليه مفتاح «يشتغل مع الويندوز» — وإلا البرنامج ما يفتح مع ويندوز.
    try:
        from . import autostart

        target = autostart.exe_in_command(autostart.registered())
        if target and autostart.in_versions_dir(target):
            protected.add(Path(target).parent.name)
    except Exception:  # noqa: BLE001
        pass
    for name, exe in folders:
        if name in protected:
            continue
        try:
            shutil.rmtree(exe.parent)
            note("removed old build %s" % name)
        except OSError:
            pass


def clear_leftovers() -> None:
    """نمسح أي تنزيل نص أو نسخة قديمة متبدّلة من تحديث ما كمّل."""
    try:
        for part in versions_dir().glob("*.part"):
            part.unlink()
    except OSError:
        pass
    exe = running_exe()
    if exe is None:
        return
    for leftover in (exe.with_name(exe.name + ".new"),):
        try:
            if leftover.is_file():
                leftover.unlink()
        except OSError:
            pass
