# -*- coding: utf-8 -*-
"""🧠 پل تصویرساز در چتِ عادی + قرارداد WebAI2API + اعلان ادمین + sweep.

همه‌چیز بدون شبکه و بدون Mongo: regex های نیت، استخراج پرامپت، نگاشت مدل
WebAI2API (شناسهٔ «نوع‌سایت/مدل» + پسوند نسبت)، هرزنامه‌بند اعلان ادمین و
ثبتِ جابِ روزانهٔ پاک‌سازی فایل‌های تصویر.
"""
import ast
import os
import sys
import unittest

import _rtloop

sys.path.insert(0, os.path.dirname(__file__))  # _rtloop خارجِ discover

os.environ.setdefault("MONGODB_URI", "mongodb://127.0.0.1:27017")
os.environ.setdefault("TELEGRAM_TOKEN", "123:test")

from backend.services import ai_solver as asv  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ImageIntentRegexTests(unittest.TestCase):
    """«عکس بساز» در چتِ عادی تشخیص داده می‌شود؛ درِ شک = چتِ عادی."""

    POSITIVE = (
        "یه عکس از نورون بساز",
        "برام یه تصویر از قلب بکش",
        "لوگوی هامزیار رو بساز",
        "می‌تونی یه پوستر از سلول بسازی؟",
        "عکس بساز",
        "یک نقاشی از دستگاه گوارش بساز لطفاً",
        "آواتار درست کنم می‌تونی بسازی؟",
        "draw an image of a neuron",
        "generate a picture of the heart",
        "can you create a logo for my club",
        "تصویرسازی کن از سیناپس",
        "یه عکس از میتوکندری می‌خوام بسازم",
    )
    NEGATIVE = (
        "عکس سلول رو می‌تونی توضیح بدی؟",
        "این تصویر چه ساختاری نشون می‌ده؟",
        "تفاوت عکس و تصویر در اسلاید چیه",
        "چرا در این عکس غشای سلولی دیده نمی‌شه؟",
        "اسلاید بسازم بهتره یا خلاصه‌نویسی؟",   # فعلِ ساخت بدون اسمِ تصویر
        "اسلاید بعدی درس فیزیولوژی دربارهٔ چیست؟",
        "describe the image of a neuron in the textbook",
        "how do images form on the retina",
        "بساز",                          # فقط فعل — بدون اسم تصویر
        "عکس",                           # فقط اسم — بدون فعل
    )

    def test_positive_intents(self):
        for t in self.POSITIVE:
            with self.subTest(msg=t):
                self.assertTrue(asv._image_intent_hit(t), f"باید نیت تصویر باشد: {t}")

    def test_negative_intents(self):
        for t in self.NEGATIVE:
            with self.subTest(msg=t):
                self.assertFalse(asv._image_intent_hit(t), f"نباید نیت تصویر باشد: {t}")

    def test_bare_question_about_anatomy_is_not_image_intent(self):
        # «میشه ... تصویر ...» بدون فعلِ ساخت نباید به تصویرساز برود
        self.assertFalse(asv._image_intent_hit("میشه دربارهٔ تصویربرداری از قلب توضیح بدی؟"))

    def test_explain_with_bede_is_not_image_intent(self):
        # فعلِ «بده/بدی» در «توضیح بده» درخواستِ توضیح است، نه ساختِ تصویر
        self.assertFalse(asv._image_intent_hit("عکس سلول رو می‌تونی توضیح بدی؟"))
        self.assertFalse(asv._image_intent_hit("یه عکس از این اسلاید بده و توضیح بده"))

    def test_compound_word_with_sazi_is_not_a_verb(self):
        self.assertFalse(asv._image_intent_hit("امروز کلاس تصویرسازی دارم"))
        self.assertFalse(asv._image_intent_hit("عکس پروتئین‌سازی در سلول رو دیدیم"))

    def test_bede_right_after_noun_is_image_intent(self):
        self.assertTrue(asv._image_intent_hit("یه عکس از قلب بده"))


class ImagePromptExtractTests(unittest.TestCase):
    def test_subject_after_az(self):
        self.assertEqual(asv._extract_image_prompt("یه عکس از نورون بساز"), "نورون")

    def test_verb_and_article_stripped(self):
        got = asv._extract_image_prompt("برام یه تصویر از قلب بکش")
        self.assertIn("قلب", got)
        self.assertNotIn("بکش", got)
        self.assertNotRegex(got, r"^\s*(?:یه|یک)")

    def test_too_short_means_ask_back(self):
        # «عکس بساز» → موضوع ندارد ⇒ رشتهٔ کوتاه/خالی ⇒ هوشیار می‌پرسد
        self.assertLess(len(asv._extract_image_prompt("عکس بساز")), asv.IMAGE_PROMPT_MIN)

    def test_english(self):
        got = asv._extract_image_prompt("draw an image of a neuron with synapses")
        self.assertIn("neuron", got.lower())

    def test_ezafe_noun_not_mangled(self):
        # «لوگویِ …» نباید به «ی هامزیار» تبدیل شود
        self.assertEqual(asv._extract_image_prompt("لوگوی هامزیار رو بساز"), "لوگوی هامزیار رو")

    def test_noun_then_subject_without_az(self):
        self.assertEqual(asv._extract_image_prompt("عکس قلب بساز"), "قلب")

    def test_english_prep_only_falls_back_to_whole_sentence(self):
        self.assertEqual(
            asv._extract_image_prompt("can you create a logo for my club"),
            "can you create a logo for my club")

    def test_zwnj_in_gap(self):
        # نیم‌فاصله (\u200c) جزء واژه است و نباید الگو را بشکند
        self.assertTrue(asv._image_intent_hit("یه عکس از میتوکندری می‌خوام بسازم"))
        self.assertEqual(asv._extract_image_prompt("یه عکس از میتوکندری می‌خوام بسازم"), "میتوکندری")
        self.assertEqual(asv._extract_image_prompt("می‌تونی یه پوستر از سلول بسازی؟"), "سلول")


class Web2ApiModelMappingTests(unittest.TestCase):
    """سورس foxhui/WebAI2API: مدل‌ها «نوع‌سایت/مدل» و نسبت با پسوند."""

    def test_prefixed_model_kept(self):
        m = "google_flow/gemini-2.5-flash-image-preview"
        self.assertEqual(asv._web2api_model_for(m, "1:1"), m)

    def test_landscape_suffix_added(self):
        m = "google_flow/gemini-3-pro-image-preview"
        self.assertEqual(asv._web2api_model_for(m, "16:9"), m + "-landspace")

    def test_portrait_suffix_added_without_prefix(self):
        self.assertEqual(
            asv._web2api_model_for("imagen-4", "9:16"), "imagen-4-portrait")

    def test_suffix_not_duplicated(self):
        m = "google_flow/gemini-2.5-flash-image-preview-portrait"
        self.assertEqual(asv._web2api_model_for(m, "16:9"), m)

    def test_non_flow_model_untouched(self):
        m = "google_flow/gemini-3-pro"
        self.assertEqual(asv._web2api_model_for(m, "16:9"), m)


class _Notifs(list):
    """جانشین سبکِ db.bot_notifs (insert_one)."""

    async def insert_one(self, doc):
        self.append(doc)


class AdminNotifyTests(unittest.IsolatedAsyncioTestCase):
    """اعلان ادمین فقط برای خطاهای قابل‌رفعِ ادمین و حداکثر هر ۳۰ دقیقه."""

    def setUp(self):
        import asyncio
        from backend.api.routers import ai as ai_router
        self.ai = ai_router
        self.loop = asyncio.new_event_loop()

    def tearDown(self):
        self.loop.close()

    def _run(self, coro):
        return self.loop.run_until_complete(coro)

    async def _notify(self, code, notifs):
        from unittest import mock
        with mock.patch.object(self.ai.db, "bot_notifs", notifs), \
             mock.patch.object(self.ai, "ADMIN_ID", 999), \
             mock.patch.dict(self.ai._img_admin_notify_last, {}, clear=True):
            await self.ai._notify_image_admin(code)

    def _notify_twice(self, code, notifs):
        from unittest import mock
        with mock.patch.object(self.ai.db, "bot_notifs", notifs), \
             mock.patch.object(self.ai, "ADMIN_ID", 999), \
             mock.patch.dict(self.ai._img_admin_notify_last, {}, clear=True):
            self.loop.run_until_complete(self.ai._notify_image_admin(code))
            self.loop.run_until_complete(self.ai._notify_image_admin(code))

    def test_402_notifies_admin(self):
        notifs = _Notifs()
        self._notify_twice("FLOW_NO_SUB", notifs)
        self.assertEqual(len(notifs), 1)
        self.assertEqual(notifs[0]["chat_id"], 999)
        self.assertIn("FLOW_NO_SUB", notifs[0]["text"])
        self.assertFalse(notifs[0]["sent"])

    def test_throttled_within_gap(self):
        notifs = _Notifs()
        self._notify_twice("IMAGE_AUTH_ERROR", notifs)
        self.assertEqual(len(notifs), 1, "هر کد در ۳۰ دقیقه فقط یک اعلان")

    def test_user_side_errors_do_not_notify(self):
        notifs = _Notifs()
        self.loop.run_until_complete(self._notify("GEMINI_SAFETY_BLOCK", notifs))
        self.assertEqual(len(notifs), 0)

    def test_no_admin_id_means_silence(self):
        from unittest import mock
        notifs = _Notifs()
        with mock.patch.object(self.ai.db, "bot_notifs", notifs), \
             mock.patch.object(self.ai, "ADMIN_ID", 0), \
             mock.patch.dict(self.ai._img_admin_notify_last, {}, clear=True):
            self.loop.run_until_complete(self.ai._notify_image_admin("FLOW_NO_SUB"))
        self.assertEqual(len(notifs), 0)

    def test_db_failure_never_raises(self):
        class Boom:
            async def insert_one(self, doc):
                raise RuntimeError("mongo down")

        from unittest import mock
        with mock.patch.object(self.ai.db, "bot_notifs", Boom()), \
             mock.patch.object(self.ai, "ADMIN_ID", 999), \
             mock.patch.dict(self.ai._img_admin_notify_last, {}, clear=True):
            self.loop.run_until_complete(self.ai._notify_image_admin("FLOW_NO_SUB"))


class SweepWiringTests(unittest.TestCase):
    """جابِ روزانهٔ پاک‌سازی فایل‌های تصویر باید در bot.py ثبت شده باشد."""

    def _bot_ast(self):
        with open(os.path.join(ROOT, "backend", "bot", "bot.py"), encoding="utf-8") as f:
            return ast.parse(f.read())

    def test_job_function_defined_and_scheduled(self):
        tree = self._bot_ast()
        names = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        self.assertIn("image_files_sweep_job", names)
        src = open(os.path.join(ROOT, "backend", "bot", "bot.py"), encoding="utf-8").read()
        self.assertIn("name='image_files_sweep'", src)

    def test_image_jobs_sweep_exists(self):
        from backend.services import image_jobs
        self.assertTrue(callable(getattr(image_jobs, "sweep_expired", None)))
        self.assertEqual(int(getattr(image_jobs, "TTL_DAYS", 0)), 30)


if __name__ == "__main__":
    unittest.main()
