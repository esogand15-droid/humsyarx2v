# -*- coding: utf-8 -*-
"""Regression tests for security and reliability fixes applied in this audit."""
from __future__ import annotations

import asyncio
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class BootstrapOnceTests(unittest.TestCase):
    def test_lifespan_starts_single_shielded_bootstrap_task(self):
        src = (ROOT / "backend/api/main.py").read_text(encoding="utf-8")
        self.assertIn("asyncio.shield(_bootstrap_task)", src)
        self.assertEqual(src.count("create_task(_bootstrap_deferred())"), 1,
                         "bootstrap must never be launched twice")


class MigrationV6Tests(unittest.TestCase):
    def test_v6_migration_is_invoked(self):
        src = (ROOT / "backend/database/migrations.py").read_text(encoding="utf-8")
        self.assertIn("await _migrate_v6_rank_presentation(db)", src)


class BrokenImportTests(unittest.TestCase):
    def test_no_broken_dotted_import_attribute_access(self):
        for rel in ("backend/database/finance.py", "backend/bot/bot.py", "backend/bot/subscription.py"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("__import__('backend.core.time_utils').utc_now_iso()", text)
            self.assertNotIn('__import__("backend.core.time_utils").utc_now_iso()', text)
            self.assertNotIn("__import__('backend.bot.utils').send_audit_log", text)


class ReaderSecretTests(unittest.TestCase):
    def test_no_hardcoded_reader_secret_in_source(self):
        for rel in ("backend/api/routers/web_reader.py", "backend/services/pdf_renderer.py"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("humsyar-reader-secret-salt", text)


class TTLFieldTests(unittest.TestCase):
    def test_image_jobs_uses_bson_datetime_for_ttl(self):
        text = (ROOT / "backend/services/image_jobs.py").read_text(encoding="utf-8")
        self.assertIn("'created_at': now_utc(),", text)

    def test_ink_sync_log_uses_bson_datetime_for_ttl(self):
        text = (ROOT / "backend/api/routers/web_ink.py").read_text(encoding="utf-8")
        self.assertIn('"created_at": now_utc(),', text)


class TelegramHTMLTests(unittest.TestCase):
    def test_telegram_send_awaits_shared_http_client(self):
        text = (ROOT / "backend/api/telegram_send.py").read_text(encoding="utf-8")
        self.assertIn("client = await get_shared_client(", text)

    def test_start_handler_escapes_user_names(self):
        text = (ROOT / "backend/bot/start.py").read_text(encoding="utf-8")
        for expected in ("{_esc(first_name)}", "{_esc(user.get('name', ''))}", "{_esc(name)}"):
            self.assertIn(expected, text)


class BlacklistTests(unittest.TestCase):
    def test_auth_rejects_blacklisted_users_on_all_sessions(self):
        text = (ROOT / "backend/api/auth.py").read_text(encoding="utf-8")
        self.assertEqual(text.count('or db_user.get("blacklisted")'), 3)


class CredentialTemplateTests(unittest.TestCase):
    def test_env_template_contains_placeholders_only(self):
        text = (ROOT / ".env.example").read_text(encoding="utf-8")
        values = {}
        for line in text.splitlines():
            if line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
        self.assertEqual(values["TELEGRAM_TOKEN"], "PUT_YOUR_TELEGRAM_BOT_TOKEN_HERE")
        self.assertEqual(values["ADMIN_ID"], "PUT_YOUR_TELEGRAM_ADMIN_ID_HERE")
        self.assertEqual(values["TELEGRAM_API_ID"], "PUT_YOUR_TELEGRAM_API_ID_HERE")
        self.assertEqual(values["TELEGRAM_API_HASH"], "PUT_YOUR_TELEGRAM_API_HASH_HERE")
        self.assertEqual(values["MONGODB_URI"], "mongodb://USER:PASSWORD@HOST:27017/humsyar?authSource=admin")

    def test_mtproto_has_no_hardcoded_fallback_credentials(self):
        text = (ROOT / "backend/services/telegram_downloader.py").read_text(encoding="utf-8")
        self.assertNotIn("34514776", text)
        self.assertNotIn("7f1426930f421bc5bcbeef4e33184027", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
