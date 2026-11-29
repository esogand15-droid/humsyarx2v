# -*- coding: utf-8 -*-
"""Focused regression tests for approved backend media fixes (#215)."""
from __future__ import annotations

import asyncio
import os
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

# The DB module validates MONGODB_URI at import time; no connection is made
# in these tests, so a harmless local URI is enough to import the modules.
os.environ.setdefault("MONGODB_URI", "mongodb://127.0.0.1:27017/humsyar_test")

from backend.api import telegram_send as ts


class _FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


def _run(coro):
    return asyncio.run(coro)


def test_file_path_cache_never_stores_token_bearing_url(monkeypatch):
    """Cache holds only Telegram file_path; URL is rebuilt just in time."""
    token = "123456:super-secret-token"
    fake_path = "photos/file_42.jpg"
    client = AsyncMock()
    client.get = AsyncMock(return_value=_FakeResponse(
        200, {"ok": True, "result": {"file_path": fake_path}}))
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)

    monkeypatch.setattr(ts, "BOT_TOKEN", token)
    monkeypatch.setattr(ts, "API_BASE", f"https://api.telegram.org/bot{token}")
    monkeypatch.setattr(ts.httpx, "AsyncClient", lambda *a, **kw: client)
    ts._FILE_PATH_CACHE.clear()

    expected = f"https://api.telegram.org/file/bot{token}/{fake_path}"
    assert _run(ts.telegram_file_url("FID")) == expected
    assert _run(ts.telegram_file_url("FID")) == expected
    assert client.get.call_count == 1  # 300s cache still avoids repeated getFile

    cached = ts._FILE_PATH_CACHE["FID"][0]
    assert cached == fake_path
    assert token not in cached
    assert "api.telegram.org/file/bot" not in cached
    assert all(token not in str(entry) for entry in ts._FILE_URL_CACHE.values())


def test_lifespan_shutdown_stops_mtproto_singleton(monkeypatch):
    """FastAPI lifespan shutdown owns the MTProto client cleanup too."""
    import backend.api.main as api_main

    called = AsyncMock()

    async def _fake_shared_client():
        return MagicMock()

    async def _fake_aclose():
        return None

    monkeypatch.setattr("backend.services.http_client.get_shared_client",
                        _fake_shared_client, raising=False)
    monkeypatch.setattr("backend.services.http_client.aclose_shared_client",
                        _fake_aclose, raising=False)
    monkeypatch.setattr("backend.services.telegram_downloader.stop_mtproto_downloader_client",
                        called, raising=False)

    async def _scenario():
        async with api_main.lifespan(MagicMock()):
            pass

    with patch("backend.database.migrations.run_migrations", new_callable=AsyncMock), \
         patch.object(api_main.db, "bootstrap_shared", new_callable=AsyncMock,
                      return_value={}), \
         patch.object(api_main.questions, "ensure_indexes", new_callable=AsyncMock,
                      return_value={}), \
         patch.object(api_main.db, "notif_runs_close_stale", new_callable=AsyncMock), \
         patch("backend.services.url_import_service.recover_stale_jobs",
               new_callable=AsyncMock, return_value=0):
        _run(_scenario())

    called.assert_awaited_once()


def test_cloud_stream_error_logs_class_only_and_closes():
    """Mid-stream upstream error ends cleanly; no URL/token reaches logs."""
    token = "999:leaked-token"
    url = f"https://api.telegram.org/file/bot{token}/doc.pdf"

    upstream = AsyncMock()
    upstream.status_code = 206
    upstream.headers = {}

    async def _chunks(_size):
        yield b"ok"
        raise httpx.ReadError("boom")

    upstream.aiter_bytes = _chunks
    upstream.aclose = AsyncMock()
    client = AsyncMock()
    client.build_request = MagicMock(return_value=MagicMock())
    client.send = AsyncMock(return_value=upstream)
    client.aclose = AsyncMock()
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(ts.httpx, "AsyncClient", lambda *a, **kw: client)
    monkeypatch.setattr(ts, "telegram_file_url", AsyncMock(return_value=url))
    try:
        response = _run(ts.proxy_telegram_preview("FID", "application/pdf", "a.pdf"))
        with patch.object(ts.logger, "warning") as log:
            assert _run(_collect(response)) == b"ok"
        assert log.call_count == 1
        rendered = str(log.call_args)
        assert token not in rendered
        assert "ReadError" in rendered
        upstream.aclose.assert_awaited_once()
        client.aclose.assert_awaited_once()
    finally:
        monkeypatch.undo()


async def _collect(response):
    out = b""
    async for chunk in response.body_iterator:
        out += chunk
    return out
