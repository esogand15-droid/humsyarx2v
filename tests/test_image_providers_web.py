# -*- coding: utf-8 -*-
"""🌊 ارائه‌دهنده‌های تصویرِ وب‌محور — Google Flow (useapi.net) و WebAI2API.

تست‌های provider با httpx.MockTransport از هوک رسمی _image_http_client
(الگوی test_w8_image_gen.py) — توابع واقعی ai_solver صدا زده می‌شوند.
"""
import base64
import os
import sys
import unittest
from unittest import mock

import httpx

import _rtloop

sys.path.insert(0, os.path.dirname(__file__))  # _rtloop خارجِ discover

# provider فقط به HTTP نیاز دارد؛ Mongo را مثل test_w8 با env آزمایشی می‌پذیریم
os.environ.setdefault("MONGODB_URI", "mongodb://127.0.0.1:27017")
os.environ.setdefault("TELEGRAM_TOKEN", "123:test")

from backend.services import ai_solver as asv  # noqa: E402

FAKE_JPG = base64.b64encode(b"\xff\xd8\xff\xe0fakejpeg").decode()


def _mk_transport(handler):
    return httpx.MockTransport(handler)


class FlowProviderTests(unittest.TestCase):
    """POST /images همگام useapi — موفقیت/خطا/نگاشت‌ها."""

    def _run(self, handler, **kw):
        factory = lambda timeout: httpx.AsyncClient(  # noqa: E731
            transport=_mk_transport(handler), timeout=timeout)
        with mock.patch.object(asv, "_image_http_client", factory):
            return self.loop.run(
                asv.generate_image("tok", kw.get('model', 'nano-banana-2'),
                                   kw.get('prompt', 'یک نمودار قلب'),
                                   kw.get('aspect', '1:1'),
                                   provider='flow',
                                   provider_config={'flow_email': kw.get('email', 'u@gmail.com')}))

    def setUp(self):
        _rtloop.adopt()
        self.loop = _rtloop

    def test_flow_success_encoded_image(self):
        def handler(request):
            body = request.read().decode()
            assert '"email":"u@gmail.com"' in body, body
            assert 'nano-banana' in body
            return httpx.Response(200, json={
                "media": [{"image": {"generatedImage": {"encodedImage": FAKE_JPG}}}]})
        res = self._run(handler)
        self.assertEqual(res['mime'], 'image/jpeg')
        self.assertEqual(res['data_b64'], FAKE_JPG)

    def test_flow_success_fife_url_download(self):
        def handler(request):
            if request.url.path.endswith('/images'):
                return httpx.Response(200, json={
                    "media": [{"image": {"generatedImage": {"fifeUrl": "https://img.example/x.jpg"}}}]})
            return httpx.Response(200, content=b"\xff\xd8jpeg-bytes")
        res = self._run(handler)
        self.assertEqual(res['mime'], 'image/jpeg')
        self.assertEqual(
            base64.b64decode(res['data_b64']), b"\xff\xd8jpeg-bytes")

    def test_flow_missing_email_is_clear_error(self):
        def handler(request):  # pragma: no cover — نباید صدا شود
            raise AssertionError("بدون email نباید درخواست برود")
        with self.assertRaises(asv.AiImageError) as ctx:
            self._run(handler, email='')
        self.assertEqual(ctx.exception.code, 'FLOW_NO_EMAIL')

    def test_flow_402_maps_to_subscription(self):
        def handler(request):
            return httpx.Response(402, json={"error": "no subscription"})
        with self.assertRaises(asv.AiImageError) as ctx:
            self._run(handler)
        self.assertEqual(ctx.exception.code, 'FLOW_NO_SUB')

    def test_flow_400_maps_to_invalid_request(self):
        def handler(request):
            return httpx.Response(400, json={"error": "moderation"})
        with self.assertRaises(asv.AiImageError) as ctx:
            self._run(handler)
        self.assertEqual(ctx.exception.code, 'IMAGE_INVALID_REQUEST')

    def test_flow_model_mapping_pro(self):
        def handler(request):
            body = request.read().decode()
            assert '"nano-banana-pro"' in body, body
            return httpx.Response(200, json={
                "media": [{"image": {"generatedImage": {"encodedImage": FAKE_JPG}}}]})
        self._run(handler, model='nano-banana-pro')


class Web2ApiProviderTests(unittest.TestCase):
    """پل WebAI2API — استخراج تصویر از پاسخ SSE chat/completions."""

    def setUp(self):
        _rtloop.adopt()
        self.loop = _rtloop

    def _run(self, handler, **kw):
        factory = lambda timeout: httpx.AsyncClient(  # noqa: E731
            transport=_mk_transport(handler), timeout=timeout)
        with mock.patch.object(asv, "_image_http_client", factory):
            return self.loop.run(
                asv.generate_image("tok", kw.get('model', 'gemini-3-pro'),
                                   kw.get('prompt', 'عکس'),
                                   kw.get('aspect', '1:1'),
                                   provider='web2api',
                                   provider_config={'web2api_base': kw.get('base', 'http://127.0.0.1:3000/v1')}))

    @staticmethod
    def _sse(content: str) -> bytes:
        import json as _json
        lines = [b": keepalive"]
        for piece in (content[:len(content) // 2], content[len(content) // 2:]):
            lines.append(b"data: " + _json.dumps(
                {"choices": [{"delta": {"content": piece}}]}).encode())
        lines.append(b"data: [DONE]")
        return b"\n".join(lines) + b"\n"

    def test_web2api_data_url_in_markdown(self):
        png = base64.b64encode(b"\x89PNGfake").decode()
        content = f"بفرما:\n\n![عکس](data:image/png;base64,{png})"
        def handler(request):
            return httpx.Response(200, content=self._sse(content))
        res = self._run(handler)
        self.assertEqual(res['mime'], 'image/png')
        self.assertEqual(base64.b64decode(res['data_b64']), b"\x89PNGfake")

    def test_web2api_image_url_part(self):
        png = base64.b64encode(b"\x89PNGpart").decode()
        def handler(request):
            import json as _json
            chunk = {"choices": [{"delta": {"content": [
                {"type": "text", "text": "این هم عکس"},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png}"}},
            ]}}]}
            body = b"data: " + _json.dumps(chunk).encode() + b"\ndata: [DONE]\n"
            return httpx.Response(200, content=body)
        res = self._run(handler)
        self.assertEqual(res['mime'], 'image/png')

    def test_web2api_http_url_downloaded(self):
        def handler(request):
            if request.url.path.endswith('/chat/completions'):
                content = "![x](https://img.example/out.png)"
                return httpx.Response(200, content=self._sse(content))
            return httpx.Response(200, content=b"PNGDL", headers={
                "content-type": "image/png"})
        res = self._run(handler)
        self.assertEqual(res['mime'], 'image/png')
        self.assertEqual(base64.b64decode(res['data_b64']), b"PNGDL")

    def test_web2api_no_image_is_clear_error(self):
        def handler(request):
            return httpx.Response(200, content=self._sse("متنی بدون عکس"))
        with self.assertRaises(asv.AiImageError) as ctx:
            self._run(handler)
        self.assertEqual(ctx.exception.code, 'IMAGE_PARSE_FAILED')

    def test_web2api_401_maps_to_auth(self):
        def handler(request):
            return httpx.Response(401, json={"error": "bad key"})
        with self.assertRaises(asv.AiImageError) as ctx:
            self._run(handler)
        self.assertEqual(ctx.exception.code, 'IMAGE_AUTH_ERROR')


class RoutingTests(unittest.TestCase):
    """مسیریابی dispatcher و نگاشت مدل→provider."""

    def test_detect_flow_models(self):
        self.assertEqual(asv._detect_provider_for_model('nano-banana-2'), 'flow')
        self.assertEqual(asv._detect_provider_for_model('nano-banana-pro'), 'flow')
        self.assertEqual(asv._detect_provider_for_model('nano-banana-2-lite'), 'flow')
        self.assertEqual(asv._detect_provider_for_model('gemini-3.1-flash-lite-image'), 'gemini')

    def test_flow_model_in_catalog(self):
        ids = {m[0] for m in asv.IMAGE_MODEL_CATALOG}
        self.assertIn('nano-banana-2-lite', ids)
        self.assertIn('nano-banana-pro', ids)

    def test_providers_registered(self):
        self.assertIn('flow', asv.PROVIDERS)
        self.assertIn('web2api', asv.PROVIDERS)
        self.assertTrue(asv.PROVIDERS['flow']['url'])
        self.assertTrue(asv.PROVIDERS['web2api']['url'])


if __name__ == '__main__':
    unittest.main()
