# -*- coding: utf-8 -*-
"""گارد لایهٔ نمایش اعلانات: برچسبها بدون ایموجی، آیکون SVG، تاریخ تهران.

بدون Mongo: فقط ساختار کاتالوگ و کد منبع را بررسی میکند.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class NotifPresentationTests(unittest.TestCase):
    def test_catalog_labels_have_no_emoji(self):
        src = (ROOT / "backend" / "database" / "core.py").read_text(encoding="utf-8")
        start = src.index("NOTIF_CATALOG = [")
        end = src.index("]", start)
        block = src[start:end]
        emoji = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]")
        self.assertEqual(emoji.findall(block), [], "ایموجی در برچسب دسته اعلان")

    def test_catalog_exposes_svg_icon_keys(self):
        src = (ROOT / "backend" / "database" / "core.py").read_text(encoding="utf-8")
        self.assertIn("NOTIF_CAT_ICON", src)
        self.assertIn("'icon': self.NOTIF_CAT_ICON.get", src)
        self.assertIn("'resources': 'i-book-open'", src)

    def test_prestige_rank_up_is_grouped_and_pref_gated(self):
        src = (ROOT / "backend" / "database" / "prestige.py").read_text(encoding="utf-8")
        self.assertIn('gamification:{uid}:{today}', src)
        self.assertIn("self.notify_user(", src)

    def test_date_helper_is_tehran_and_shared(self):
        fa = (ROOT / "apps" / "student" / "src" / "lib" / "fa.ts").read_text(encoding="utf-8")
        self.assertIn("fa-IR-u-ca-persian", fa)
        self.assertIn("timeZone: TEHRAN_TZ", fa)
        self.assertIn("export function faDateTime", fa)
        screen = (ROOT / "apps" / "student" / "src" / "screens" / "NotificationsScreen.tsx").read_text(encoding="utf-8")
        self.assertIn("faDateTime(iso)", screen)
        self.assertNotIn("new Intl.DateTimeFormat", screen)


if __name__ == "__main__":
    unittest.main()
