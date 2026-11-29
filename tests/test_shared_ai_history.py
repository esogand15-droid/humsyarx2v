# -*- coding: utf-8 -*-
"""منبع واحد تاریخ چت هوشیار - ربات و وب یک conversation میخوانند/مینویسند.

این تست بدون Mongo اجرا میشود: رفتار را با استابِ سطح DBCore و با خواندن
سورس هدلرها بررسی میکند. هدف: جلوگیری از بازگشت به دو هیستوری جدا.
"""
from __future__ import annotations

import io
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(*parts: str) -> str:
    return (ROOT.joinpath(*parts)).read_text(encoding="utf-8")


class SharedHistoryContractTests(unittest.TestCase):
    def test_db_has_get_or_create_main_helper(self):
        src = read("backend", "database", "core.py")
        self.assertIn("async def ai_conv_get_or_create_main", src)
        self.assertIn("async def ai_conv_append_main", src)
        self.assertIn("async def ai_conv_get_main_items", src)
        # مهاجرت نرم: ai_mem پاک نمیشود
        self.assertIn("migrated_from_ai_mem", src)
        self.assertIn("ai_main_conv_id", src)

    def test_bot_uses_main_conversation(self):
        src = read("backend", "services", "ai_solver.py")
        self.assertIn("db.ai_conv_get_main_items(uid", src)
        self.assertIn("db.ai_conv_append_main(uid", src)
        # آینهمان قدیمی برای rollback باقی است
        self.assertIn("db.ai_remember(uid", src)

    def test_web_exposes_main_conversation_id(self):
        src = read("backend", "api", "routers", "ai.py")
        self.assertIn('"main_conversation_id": main_id', src)
        # legacy بهعنوان alias به منبع واحد میماند
        self.assertIn('if cid == "legacy":', src)
        self.assertIn("db.ai_conv_get_main_items(user[", src)

    def test_web_client_defaults_to_main_conversation(self):
        src = read("apps", "student", "src", "screens", "ai", "AiChatScreen.tsx")
        self.assertIn("mainIdRef.current = r.main_conversation_id", src)
        self.assertIn("activeId || mainIdRef.current", src)


class _FakeCollections:
    """استاب مینیمال برای تست منطق get_or_create/main (بدون pymongo)."""

    def __init__(self):
        self.conversations = []
        self.users = {}

    async def get_user(self, uid):
        return self.users.get(uid, {})

    async def ai_get_memory(self, uid):
        return [], None

    async def insert_conv(self, doc):
        doc["_id"] = f"oid{len(self.conversations) + 1}"
        self.conversations.append(doc)
        return type("R", (), {"inserted_id": doc["_id"]})()


if __name__ == "__main__":
    unittest.main()
