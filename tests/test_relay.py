# -*- coding: utf-8 -*-
"""اختبارات عنوان الوسيط: الوسيط الميت ينستبدل، والحي يبقى."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import relay  # noqa: E402
from app.bot_api import API_BASE, clean_base  # noqa: E402


class RelayTest(unittest.TestCase):
    def test_netlify_is_dead(self):
        self.assertTrue(relay.is_dead(
            "https://multaqa-proxy.netlify.app/9e1f82830e24df879b49163f349db9e9e9c9dad8"))

    def test_empty_and_other_hosts_are_not_dead(self):
        self.assertFalse(relay.is_dead(""))
        self.assertFalse(relay.is_dead("https://example.test/relay"))

    def test_dead_base_falls_back_to_default(self):
        self.assertEqual(
            clean_base("https://multaqa-proxy.netlify.app/9e1f82830e24df879b49163f349db9e9e9c9dad8"),
            relay.default_base(API_BASE),
        )

    def test_empty_base_uses_default(self):
        self.assertEqual(clean_base(""), relay.default_base(API_BASE))

    def test_live_base_is_kept(self):
        self.assertEqual(clean_base("https://example.test/relay/"), "https://example.test/relay")


if __name__ == "__main__":
    unittest.main(verbosity=2)
