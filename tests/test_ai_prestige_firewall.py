# -*- coding: utf-8 -*-
"""🎭 پرستیژ — خطاهای فنیِ provider هرگز به دانشجو نرسند.

فایروال در ریشهٔ AIError.str() قرار دارد، پس تمام مسیرها (ربات، وب JSON،
SSE، جزوهنویس، Live و ویس) پوشش داده میشوند. متن فنی فقط از طریق
raw_error_text() در لاگ و پیام ادمین میماند.
"""
import os
import sys
import unittest

import _rtloop

sys.path.insert(0, os.path.dirname(__file__))  # _rtloop خارجِ discover

os.environ.setdefault("MONGODB_URI", "mongodb://127.0.0.1:27017")
os.environ.setdefault("TELEGRAM_TOKEN", "123:test")

from backend.services import ai_solver as asv  # noqa: E402


RAW_LIVE_ERROR = (
    "همه‌ی ۸ کلید گوگل برای اتصال Live امتحان شد — آخرین خطا: "
    'کلید گوگل نامعتبر یا غیرفعال است ({ "error": { "code": 401, '
    '"message": "The bound service account is deleted or disabled. '
    'The service account bound to the API key must be active.", "s })'
)
LEAK_WORDS = (
    'گوگل', 'Google', 'Gemini', 'جمنای', 'API', 'api', '8', '۸',
    '401', 'KB', 'service account', 'سرویس\u200cاکانت', 'OpenRouter',
    'useapi', 'model', 'مدل', '{', '}', 'http',
)


class PrestigeFirewallTests(unittest.TestCase):
    def test_live_raw_error_is_replaced(self):
        err = asv.AIConfigError(RAW_LIVE_ERROR)
        shown = str(err)
        for w in LEAK_WORDS:
            with self.subTest(leak=w):
                self.assertNotIn(w, shown)
        self.assertTrue(shown)
        self.assertIn('هوشیار', shown)

    def test_raw_technical_text_is_still_available_for_admin(self):
        err = asv.AIConfigError(RAW_LIVE_ERROR)
        self.assertEqual(asv.raw_error_text(err), RAW_LIVE_ERROR)
        # جزئیاتِ ساختاریافته هم جدا نگه داشته میشود
        err2 = asv.AIConfigError('پیام فنی', detail='service account deleted')
        self.assertEqual(err2.detail, 'service account deleted')
        self.assertNotIn('service account', str(err2).lower())

    def test_clean_persian_user_message_is_kept(self):
        clean = "هوشیار الان نمی\u200cتونه جواب بده — چند لحظه بعد دوباره امتحان کن."
        self.assertEqual(str(asv.AIError(clean)), clean)
        self.assertEqual(str(asv.AIQuotaError("ظرفیت هوشیار پر شده")),
                         "ظرفیت هوشیار پر شده")

    def test_all_hardcoded_provider_messages_are_masked(self):
        dangerous = (
            "سقف رایگان API برای امروز پر شده",
            "خطای ۴۰۲ (نیاز به پرداخت) از گوگل",
            "مدلی برای تولید جزوه پاسخ نداد",
            "Model gemini-3 failed with 503",
            "هیچ کلید فعالی برای Google Gemini یافت نشد",
            "ارائه\u200cدهنده\u200cی groq پشتیبانی نمیشود",
            "تمام ۵ کلید امتحان شد و 모두 شکست خوردند",
        )
        for msg in dangerous:
            with self.subTest(msg=msg):
                shown = str(asv.AIError(msg))
                self.assertNotEqual(shown, msg)
                self.assertTrue(shown)

    def test_quota_and_config_get_distinct_public_messages(self):
        q = str(asv.AIQuotaError("سهمیه Gemini پر شد (429)"))
        c = str(asv.AIConfigError("کلید Google Invalid 403"))
        self.assertIn('ظرفیت', q)
        self.assertIn('در دسترس', c)
        self.assertNotEqual(q, c)

    def test_explicit_public_text_wins(self):
        err = asv.AIConfigError("Technical service account failure detail",
                                public="هوشیار موقتاً در دسترس نیست.")
        self.assertEqual(str(err), "هوشیار موقتاً در دسترس نیست.")

    def test_key_failover_wrapper_is_not_rendered_to_student(self):
        # دقیقاً همان الگویی که خطای «۸ کلید…» را میساخت
        wrapped = asv.AIConfigError(
            "همه‌ی ۸ کلید امتحان شد و آخرین خطا: service account disabled 403")
        shown = str(wrapped)
        self.assertNotIn('کلید', shown)
        self.assertNotIn('403', shown)
        self.assertNotIn('service account', shown)


if __name__ == "__main__":
    unittest.main()
