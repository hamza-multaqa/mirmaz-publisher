# -*- coding: utf-8 -*-
"""اختبارات التحديث الذاتي: مقارنة النسخ، ملف التحديث، التنزيل والبصمة، التبديل."""
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.error import URLError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())

from app import update  # noqa: E402


class FakeResponse:
    def __init__(self, data: bytes, status: int = 200, length=None):
        self.data = data
        self.status = status
        self.headers = {"Content-Length": str(len(data) if length is None else length)}
        self._pos = 0

    def read(self, n=None):
        if n is None:
            chunk = self.data[self._pos:]
        else:
            chunk = self.data[self._pos:self._pos + n]
        self._pos += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeOpener:
    def __init__(self, data=b"", error=None):
        self.data = data
        self.error = error
        self.requests = []

    def open(self, request, timeout=None):
        self.requests.append(request.full_url)
        if self.error:
            raise self.error
        return FakeResponse(self.data)


def manifest(version="1.3.6", payload=b"", sha=None, url="https://example.test/x.exe"):
    return {
        "version": version,
        "url": url,
        "sha256": sha or hashlib.sha256(payload).hexdigest(),
        "size": len(payload),
    }


class VersionTest(unittest.TestCase):
    def test_tuple_and_compare(self):
        self.assertEqual(update.version_tuple("v1.3.5"), (1, 3, 5))
        self.assertEqual(update.version_tuple("1.3"), (1, 3))
        self.assertTrue(update.is_newer("1.3.10", "1.3.9"))
        self.assertFalse(update.is_newer("1.3.4", "1.3.4"))
        self.assertFalse(update.is_newer("1.3.4", "1.3.5"))
        self.assertTrue(update.is_newer("1.4", "1.3.9"))
        self.assertTrue(update.is_newer("2.0.0", "1.99.99"))

    def test_safe_name(self):
        self.assertEqual(update.safe_name("1.3.5"), "1.3.5")
        self.assertEqual(update.safe_name("../x y"), "..-x-y")
        self.assertEqual(update.safe_name(""), "new")


class ManifestTest(unittest.TestCase):
    def test_accepts_valid(self):
        raw = ('{"version": "1.3.6", "url": "https://x/y.exe",'
               ' "sha256": "%s", "size": 12}' % ("a" * 64))
        got = update.parse_manifest(raw)
        self.assertEqual(got["version"], "1.3.6")
        self.assertEqual(got["size"], 12)

    def test_rejects_http_url(self):
        raw = ('{"version": "1.3.6", "url": "http://x/y.exe", "sha256": "%s"}' % ("a" * 64))
        with self.assertRaises(update.UpdateError):
            update.parse_manifest(raw)

    def test_rejects_missing_hash(self):
        raw = '{"version": "1.3.6", "url": "https://x/y.exe", "sha256": "abc"}'
        with self.assertRaises(update.UpdateError):
            update.parse_manifest(raw)

    def test_rejects_garbage(self):
        with self.assertRaises(update.UpdateError):
            update.parse_manifest("مو JSON")
        with self.assertRaises(update.UpdateError):
            update.parse_manifest("[]")

    def test_rejects_missing_version(self):
        raw = '{"url": "https://x/y.exe", "sha256": "%s"}' % ("a" * 64)
        with self.assertRaises(update.UpdateError):
            update.parse_manifest(raw)


class FetchTest(unittest.TestCase):
    def setUp(self):
        self._orig = update._opener
        os.environ["APPDATA"] = tempfile.mkdtemp()

    def tearDown(self):
        update._opener = self._orig

    def test_fetch_reads_manifest(self):
        body = ('{"version": "1.3.6", "url": "https://x/y.exe", "sha256": "%s"}'
                % ("b" * 64)).encode()
        update._opener = lambda config=None: FakeOpener(body)
        got = update.fetch("https://example.test/update.json")
        self.assertEqual(got["version"], "1.3.6")

    def test_network_failure_is_one_sentence(self):
        update._opener = lambda config=None: FakeOpener(error=URLError("name or service not known"))
        with self.assertRaises(update.UpdateError) as ctx:
            update.fetch("https://example.test/update.json")
        self.assertIn("DNS", str(ctx.exception))
        # انكتب سبب بالفشل بدفتر التحديث
        log = Path(os.environ["APPDATA"]) / "MultaqaPublisher" / "update.log"
        self.assertTrue(log.is_file())
        self.assertIn("manifest unreachable", log.read_text(encoding="utf-8"))


class StageTest(unittest.TestCase):
    def setUp(self):
        self._orig = update._opener
        self.tmp = tempfile.mkdtemp()
        os.environ["APPDATA"] = self.tmp

    def tearDown(self):
        update._opener = self._orig

    def test_download_verifies_and_places(self):
        payload = b"MZ" + b"\0" * 5000
        update._opener = lambda config=None: FakeOpener(payload)
        target = Path(self.tmp) / "x" / update.EXE_NAME
        done = update.download(manifest(payload=payload), target)
        self.assertEqual(done.read_bytes(), payload)
        self.assertFalse(list(done.parent.glob("*.part")))

    def test_bad_hash_refused_and_no_leftovers(self):
        payload = b"MZ" + b"\0" * 100
        update._opener = lambda config=None: FakeOpener(payload)
        target = Path(self.tmp) / "y" / update.EXE_NAME
        with self.assertRaises(update.UpdateError):
            update.download(manifest(payload=payload, sha="c" * 64), target)
        self.assertFalse(target.exists())
        self.assertFalse(list(target.parent.glob("*.part")))

    def test_stage_is_idempotent(self):
        payload = b"MZ" + b"\0" * 4000
        opener = FakeOpener(payload)
        update._opener = lambda config=None: opener
        rel = manifest(version="1.3.6", payload=payload)
        first = update.stage(rel)
        self.assertEqual(len(opener.requests), 1)
        second = update.stage(rel)          # نفس النسخة موجودة ومتحققة
        self.assertEqual(first, second)
        self.assertEqual(len(opener.requests), 1)
        self.assertEqual(update.staged_exe("1.3.6"), first)

    def test_newest_staged_and_prune(self):
        for version in ("1.3.5", "1.3.6", "1.3.9", "1.4.0"):
            exe = update.staged_exe(version)
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_bytes(b"MZ" + version.encode())
        self.assertEqual(update.newest_staged("1.3.5")[0], "1.4.0")
        self.assertIsNone(update.newest_staged("1.4.0"))
        update.prune_versions(keep=2, running=None)
        left = sorted(name for name, _ in update.installed_versions())
        self.assertEqual(left, ["1.3.9", "1.4.0"])

    def test_handoff_does_nothing_from_source(self):
        exe = update.staged_exe("9.9.9")
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_bytes(b"MZ")
        self.assertIsNone(update.running_exe())
        self.assertFalse(update.handoff_if_newer("1.3.5"))
        self.assertFalse(update.handoff_if_newer("1.3.5", argv=["x", "--handoff=1.3.0"]))


class HandoffBootFlagTest(unittest.TestCase):
    """علامة الإقلاع لازم تنتقل للنسخة الجديدة، وإلا «يشتغل مع الويندوز» يطلّع نافذة."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = str(self.tmp)
        exe = update.staged_exe("9.9.9")
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_bytes(b"MZ")
        self.saved_running = update.running_exe
        self.saved_popen = update.subprocess.Popen

    def tearDown(self):
        update.running_exe = self.saved_running
        update.subprocess.Popen = self.saved_popen
        if self.old is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.old

    def _capture(self):
        captured = {}

        class FakePopen:
            def __init__(self, args, **kwargs):
                captured["args"] = list(args)

        update.running_exe = lambda: Path("/x/MultaqaPublisher.exe")
        update.subprocess.Popen = FakePopen
        return captured

    def test_boot_flag_is_carried_to_the_new_version(self):
        captured = self._capture()
        self.assertTrue(update.handoff_if_newer(
            "1.4.0", argv=["MultaqaPublisher.exe", "--boot"]))
        self.assertIn("--boot", captured["args"])
        self.assertTrue(any(str(a).startswith("--handoff=") for a in captured["args"]))

    def test_no_boot_flag_when_not_booting(self):
        captured = self._capture()
        self.assertTrue(update.handoff_if_newer("1.4.0", argv=["MultaqaPublisher.exe"]))
        self.assertNotIn("--boot", captured["args"])

    def test_prune_keeps_the_folder_the_run_key_points_at(self):
        for version in ("1.3.9", "1.4.0", "1.4.9"):
            exe = update.staged_exe(version)
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_bytes(b"MZ")
        key_exe = update.staged_exe("1.4.9")
        saved = update.autostart.registered if hasattr(update, "autostart") else None
        from app import autostart as autostart_mod

        saved_registered = autostart_mod.registered
        autostart_mod.registered = lambda be=None: autostart_mod.command_for(str(key_exe))
        try:
            update.prune_versions(keep=1, running=None)
        finally:
            autostart_mod.registered = saved_registered
        left = sorted(name for name, _ in update.installed_versions())
        self.assertIn("1.4.9", left)


if __name__ == "__main__":
    unittest.main()
