# -*- coding: utf-8 -*-
"""اختبارات «يشتغل مع الويندوز».

العطل الأصلي: المفتاح ينكتب مرة وحدة بمسار الـexe الشغّال. بعد التحديث البرنامج
يشتغل من مجلد versions، والمسار القديم يمكن ينمسح — فيبقى مفتاح ويندوز يشير
لملف ماكو والبرنامج ما يفتح مع الويندوز. هسه المفتاح ينصلّح بكل تشغيل.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import autostart  # noqa: E402
from app.config import Settings  # noqa: E402


class FakeRegistry:
    supported = True

    def __init__(self, value=""):
        self.value = value
        self.writes = []

    def get(self):
        return self.value

    def set(self, value):
        self.value = value
        self.writes.append(value)
        return True

    def delete(self):
        self.writes.append(None)
        self.value = ""
        return True


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = str(self.tmp)
        self.exe = self.tmp / "MultaqaPublisher.exe"
        self.exe.write_bytes(b"MZ")
        self.settings = Settings()
        self.settings.install_path = str(self.exe)

    def tearDown(self):
        if self.old is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.old


class CommandTest(unittest.TestCase):
    def test_command_carries_boot_flag(self):
        self.assertEqual(autostart.command_for(r"C:\x\MultaqaPublisher.exe"),
                         '"C:\\x\\MultaqaPublisher.exe" --boot')

    def test_exe_is_read_back(self):
        value = autostart.command_for(r"C:\a b\MultaqaPublisher.exe")
        self.assertEqual(autostart.exe_in_command(value), r"C:\a b\MultaqaPublisher.exe")

    def test_bare_path_without_quotes(self):
        self.assertEqual(autostart.exe_in_command(r"C:\x\p.exe --boot"), r"C:\x\p.exe")

    def test_empty(self):
        self.assertEqual(autostart.exe_in_command(""), "")


class RefreshTest(Base):
    def test_writes_when_missing(self):
        be = FakeRegistry("")
        self.settings.autostart = True
        self.assertTrue(autostart.refresh(self.settings, be=be))
        self.assertEqual(be.value, autostart.command_for(str(self.exe)))

    def test_repairs_stale_path(self):
        be = FakeRegistry('"C:\\old\\gone.exe" --boot')
        self.settings.autostart = True
        autostart.refresh(self.settings, be=be)
        self.assertEqual(be.value, autostart.command_for(str(self.exe)))

    def test_keeps_correct_value_without_rewriting(self):
        be = FakeRegistry(autostart.command_for(str(self.exe)))
        self.settings.autostart = True
        self.assertTrue(autostart.refresh(self.settings, be=be))
        self.assertEqual(be.writes, [])

    def test_removes_when_switched_off(self):
        be = FakeRegistry(autostart.command_for(str(self.exe)))
        self.settings.autostart = False
        autostart.refresh(self.settings, be=be)
        self.assertEqual(be.value, "")

    def test_healthy_needs_existing_target(self):
        be = FakeRegistry(autostart.command_for(str(self.exe)))
        self.assertTrue(autostart.is_healthy(be))
        be.value = '"C:\\gone.exe" --boot'
        self.assertFalse(autostart.is_healthy(be))

    def test_healthy_needs_boot_flag(self):
        be = FakeRegistry('"%s"' % self.exe)
        self.assertFalse(autostart.is_healthy(be))


class InstallPathTest(Base):
    def test_remember_keeps_stable_path_when_running_from_versions(self):
        versions = self.tmp / "MultaqaPublisher" / "versions" / "1.4.3"
        versions.mkdir(parents=True)
        running = versions / "MultaqaPublisher.exe"
        running.write_bytes(b"MZ")
        self.assertEqual(autostart.remember_install(self.settings, current=str(running)),
                         str(self.exe))
        self.assertEqual(self.settings.install_path, str(self.exe))

    def test_remember_updates_when_running_from_user_file(self):
        other = self.tmp / "Downloads" / "MultaqaPublisher.exe"
        other.parent.mkdir(parents=True)
        other.write_bytes(b"MZ")
        autostart.remember_install(self.settings, current=str(other))
        self.assertEqual(self.settings.install_path, str(other))

    def test_target_falls_back_to_current_when_stored_missing(self):
        self.settings.install_path = str(self.tmp / "nope.exe")
        other = self.tmp / "live.exe"
        other.write_bytes(b"MZ")
        self.assertEqual(autostart.target_exe(self.settings, current=str(other)), str(other))

    def test_target_uses_stored_when_it_exists(self):
        self.assertEqual(autostart.target_exe(self.settings, current="/whatever"), str(self.exe))


class AlwaysOnTest(Base):
    """«يشتغل مع الويندوز» تلقائي دايماً — وهذا اللي كان يتوقف."""

    def test_never_registers_a_versions_path(self):
        versions = self.tmp / "MultaqaPublisher" / "versions" / "1.4.9"
        versions.mkdir(parents=True)
        running = versions / "MultaqaPublisher.exe"
        running.write_bytes(b"MZ")
        self.settings.install_path = ""
        be = FakeRegistry("")
        self.assertFalse(autostart.refresh(self.settings, be=be, current=str(running)))
        self.assertEqual(be.value, "")
        self.assertEqual(autostart.target_exe(self.settings, current=str(running)), "")

    def test_registers_the_stable_path_even_when_running_from_versions(self):
        versions = self.tmp / "MultaqaPublisher" / "versions" / "1.4.9"
        versions.mkdir(parents=True)
        running = versions / "MultaqaPublisher.exe"
        running.write_bytes(b"MZ")
        be = FakeRegistry("")
        self.assertTrue(autostart.refresh(self.settings, be=be, current=str(running)))
        self.assertEqual(be.value, autostart.command_for(str(self.exe)))

    def test_repairs_after_the_file_moves(self):
        moved = self.tmp / "Desktop" / "MultaqaPublisher.exe"
        moved.parent.mkdir(parents=True)
        moved.write_bytes(b"MZ")
        be = FakeRegistry(autostart.command_for(str(self.exe)))
        autostart.remember_install(self.settings, current=str(moved))
        self.assertTrue(autostart.refresh(self.settings, be=be, current=str(moved)))
        self.assertEqual(be.value, autostart.command_for(str(moved)))

    def test_status_names_the_registered_file(self):
        be = FakeRegistry(autostart.command_for(str(self.exe)))
        st = autostart.status(self.settings, be=be)
        self.assertTrue(st["healthy"])
        self.assertIn(str(self.exe), st["text"])
        self.assertIn("✓", st["text"])

    def test_status_when_the_target_is_gone(self):
        be = FakeRegistry('"C:\\gone\\MultaqaPublisher.exe" --boot')
        st = autostart.status(self.settings, be=be)
        self.assertFalse(st["healthy"])
        self.assertIn("ما موجود", st["text"])

    def test_status_when_not_registered(self):
        st = autostart.status(self.settings, be=FakeRegistry(""))
        self.assertFalse(st["healthy"])
        self.assertIn("لسه ما انسجّل", st["text"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
