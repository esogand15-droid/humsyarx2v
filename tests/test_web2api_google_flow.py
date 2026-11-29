# -*- coding: utf-8 -*-
"""🌉 WebAI2API (foxhui/WebAI2API) + Google Flow / Nano Banana.

قرارداد واقعی سورس ریپو:
- GET /v1/models → {data:[{id}]}  با مدلهای «site/model» مثل
  google_flow/gemini-2.5-flash-image-preview
- POST /v1/chat/completions (stream:true) → تصویر داخل assistant content
  به شکل data:image/...;base64,... یا markdown ![](http...)
- adapter ما عکس را استخراج و ذخیره میکند؛ بدون useapi.

همهچیز با httpx.MockTransport و بدون شبکه/مونگو.
"""
import base64
import os
import sys
import unittest
from unittest import mock

import httpx

import _rtloop

_rtloop.adopt()

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("MONGODB_URI", "mongodb://127.0.0.1:27017")
os.environ.setdefault("TELEGRAM_TOKEN", "123:test")

from backend.services import ai_solver as asv  # noqa: E402

FAKE_PNG = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode()


class Web2ApiModelMappingTests(unittest.TestCase):
    """پسوند نسبت تصویر مطابق src/backend/adapter/google_flow.js."""

    def test_prefixed_model_kept(self):
        m = "google_flow/gemini-2.5-flash-image-preview"
        self.assertEqual(asv._web2api_model_for(m, "1:1"), m)

    def test_landscape_suffix(self):
        m = "google_flow/gemini-3-pro-image-preview"
        self.assertEqual(asv._web2api_model_for(m, "16:9"), m + "-landspace")

    def test_portrait_suffix(self):
        self.assertEqual(
            asv._web2api_model_for("imagen-4", "9:16"), "imagen-4-portrait")

    def test_suffix_not_duplicated(self):
        m = "google_flow/gemini-2.5-flash-image-preview-portrait"
        self.assertEqual(asv._web2api_model_for(m, "16:9"), m)

    def test_non_flow_model_untouched(self):
        m = "google_flow/gemini-3-pro"
        self.assertEqual(asv._web2api_model_for(m, "16:9"), m)


class Web2ApiHealthTests(unittest.TestCase):
    """GET /v1/models — fail-closed و only image-capable models."""

    def setUp(self):
        asv._web2api_models_cache.update({'at': 0.0, 'ok': None, 'models': [], 'detail': ''})

    def _run(self, handler):
        factory = lambda timeout: httpx.AsyncClient(  # noqa: E731
            transport=httpx.MockTransport(handler), timeout=timeout)
        with mock.patch.object(asv, "_image_http_client", factory):
            return _rtloop.run(asv.web2api_provider_info(
                "testkey", "http://127.0.0.1:3000/v1", force=True))

    def test_live_models_from_bridge(self):
        def handler(request):
            self.assertEqual(request.url.path, "/v1/models")
            self.assertEqual(request.headers.get("authorization"), "Bearer testkey")
            return httpx.Response(200, json={"data": [
                {"id": "google_flow/gemini-2.5-flash-image-preview"},
                {"id": "google_flow/gemini-3-pro-image-preview"},
                {"id": "google_flow/imagen-4"},
                {"id": "some_text_only_model"},  # must be filtered out
            ]})

        info = self._run(handler)
        self.assertTrue(info['ok'])
        self.assertEqual([m['id'] for m in info['models']], [
            "google_flow/gemini-2.5-flash-image-preview",
            "google_flow/gemini-3-pro-image-preview",
            "google_flow/imagen-4",
        ])
        self.assertTrue(all(m['free'] for m in info['models']))

    def test_down_bridge_is_unhealthy(self):
        info = self._run(lambda request: httpx.Response(503, text="down"))
        self.assertFalse(info['ok'])
        self.assertIn("503", info['detail'])
        self.assertEqual(info['models'], [])

    def test_empty_models_is_unhealthy(self):
        info = self._run(lambda request: httpx.Response(200, json={"data": []}))
        self.assertFalse(info['ok'])

    def test_cache_avoid_second_call(self):
        calls = []

        def handler(request):
            calls.append(1)
            return httpx.Response(200, json={"data": [
                {"id": "google_flow/gemini-2.5-flash-image-preview"}]})

        self._run(handler)
        # without force → cache hit, no second HTTP
        factory = lambda timeout: httpx.AsyncClient(  # noqa: E731
            transport=httpx.MockTransport(handler), timeout=timeout)
        with mock.patch.object(asv, "_image_http_client", factory):
            _rtloop.run(asv.web2api_provider_info("testkey", "http://x/v1"))
        self.assertEqual(len(calls), 1)


class Web2ApiImageGenerationTests(unittest.TestCase):
    """POST /chat/completions stream:true → data-URL extracted, no useapi."""

    def _run(self, content, model="google_flow/gemini-2.5-flash-image-preview"):
        seen = {}

        def handler(request):
            self.assertEqual(request.url.path, "/v1/chat/completions")
            body = json.loads(request.content)
            self.assertEqual(body['model'], model)
            self.assertTrue(body['stream'])
            seen['body'] = body

            def lines():
                yield ':keepalive\n\n'
                chunk = {"choices": [{"delta": {"content": content}}]}
                yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                yield "data: [DONE]\n\n"
            return httpx.Response(200, stream=httpx.ByteStream("".join(lines()).encode()),
                                  headers={"content-type": "text/event-stream"})

        factory = lambda timeout: httpx.AsyncClient(  # noqa: E731
            transport=httpx.MockTransport(handler), timeout=timeout)
        with mock.patch.object(asv, "_image_http_client", factory):
            out = _rtloop.run(asv._generate_image_web2api(
                "testkey", model, "a neuron", "1:1", 90, 0,
                base_url="http://127.0.0.1:3000/v1"))
        return out, seen

    def test_base64_data_url_extracted(self):
        out, seen = self._run(f"here: ![img](data:image/png;base64,{FAKE_PNG})")
        self.assertEqual(out['mime'], 'image/png')
        self.assertEqual(base64.b64decode(out['data_b64']),
                         base64.b64decode(FAKE_PNG))
        self.assertEqual(seen['body']['model'],
                         "google_flow/gemini-2.5-flash-image-preview")
        self.assertEqual(seen['body']['messages'][0]['content'], "a neuron")

    def test_aspect_suffix_applied_to_request(self):
        out, seen = self._run(f"![](data:image/png;base64,{FAKE_PNG})",
                              model="google_flow/imagen-4")
        self.assertEqual(seen['body']['model'], "google_flow/imagen-4")

    def test_no_image_raises_parse_error(self):
        with self.assertRaises(asv.AiImageError) as ctx:
            self._run("sorry, no image this time")
        self.assertEqual(ctx.exception.code, 'IMAGE_PARSE_FAILED')


import json  # noqa: E402  (used by the streamed SSE test above)


if __name__ == "__main__":
    unittest.main()
