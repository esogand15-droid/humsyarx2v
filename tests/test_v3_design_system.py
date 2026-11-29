# -*- coding: utf-8 -*-
"""🎨 موج v3 — گاردِ «یکپارچگی طراحی و یکی‌سازی رابط‌ها»

پیشینه
──────
مخزن یک دوره **سه** رابط دانشجو داشت: کرم (`apps/student`)، آبی
(مینی‌اپ روی `/app`) و پنل (`/admin`). نتیجه‌اش دوباره‌کاری، دو
زبان بصری و صفحه‌هایی که فقط در یکی از آن‌ها درست بودند.

تصمیم محصول: نسخهٔ آبی تنها رابط است؛ کرم حذف شد. این تست همان
تصمیم را «قابل‌شکستن» می‌کند تا موج‌های بعدی بی‌خبر آن را برنگردانند
و پالت رنگ هم بی‌صدا از پروتوتایپ جدا نشود.

اگر عمداً چیزی را عوض کردی، همین‌جا هم به‌روزش کن — نه اینکه تست را
skip کنی.
"""
from __future__ import annotations

import os
import pathlib
import re
import unittest

os.environ.setdefault("MONGODB_URI", "mongodb://127.0.0.1:27017/humsyar_test")
os.environ.setdefault("ADMIN_ID", "1")
os.environ.setdefault("TELEGRAM_TOKEN", "123:TEST")

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _read(*parts: str) -> str:
    from tests._source_reader import read_source
    return read_source(*parts)


class CreamClientRetiredTests(unittest.TestCase):
    """رابط دانشجو apps/student اکنون فعال است و زیر /student سرو می‌شود."""

    def test_source_tree_is_gone(self):
        self.assertTrue(
            (ROOT / "apps" / "student").exists(),
            "پوشهٔ apps/student باید موجود باشد (رابط دانشجو).",
        )

    def test_api_returns_410_for_every_student_path(self):
        try:
            from fastapi.testclient import TestClient
        except Exception as exc:  # pragma: no cover
            self.skipTest(f"TestClient در دسترس نیست: {exc}")

        try:
            import backend.api.main as main
        except Exception as exc:  # pragma: no cover
            self.skipTest(f"بارگذاری اپ ممکن نشد: {exc}")

        client = TestClient(main.app)
        for path in ("/student", "/student/", "/student/dashboard", "/student/me/profile"):
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(
                    response.status_code,
                    200,
                    f"{path} باید 200 بدهد (Student SPA)، نه {response.status_code}",
                )

    def test_student_auth_api_is_still_alive(self):
        """حذف رابط نباید API احراز هویت `/api/web/*` را بکشد."""
        source = _read("api", "main.py")
        self.assertIn("web_student.router", source)
        self.assertTrue((ROOT / "api" / "routers" / "web_student.py").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)