# -*- coding: utf-8 -*-
"""گارد: هیچ ایموجیایی در متنهای رابط کاربری وباپ نماند (آیکون SVG فقط).

کامنتها و رشتههای wiki/meta مستثنااند؛ هدف متنی است که کاربر میبیند.
"""
from __future__ import annotations

import io
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "student" / "src"
# نمادهای رنگی/عاطفی رایج در UI. پرچمها و جداکنندهها هم شامل میشوند.
EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\U0001F1E6-\U0001F1FF]"
)


def _strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
    return text


class NoEmojiInUiTests(unittest.TestCase):
    def test_no_emoji_in_tsx_ts_ui(self):
        offenders = []
        for p in SRC.rglob("*"):
            if p.suffix not in {".tsx", ".ts"}:
                continue
            code = _strip_comments(p.read_text(encoding="utf-8"))
            for i, line in enumerate(code.splitlines(), 1):
                if EMOJI.search(line):
                    offenders.append(f"{p.relative_to(ROOT)}:{i}: {line.strip()[:100]}")
        self.assertEqual(offenders, [], "ایموجی در رابط کاربری:\n" + "\n".join(offenders))


if __name__ == "__main__":
    unittest.main()
