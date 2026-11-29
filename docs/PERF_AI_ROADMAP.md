# 🗺 نقشهٔ راه پرفورمنس و هوشیار — 2026-11-29

> وضعیت: فاز ۰ (ممیزی + رفع P1 + تصویرساز) انجام و پوش شد. بقیهٔ فازها به ترتیب اولویت اجرا می‌شوند.
> اصل ثابت: هیچ مرحله‌ای قابلیت موجود را نمی‌شکند؛ هر مرحله جدا و قابل تست.

## ✅ فاز ۰ — انجام شد (این commit)

**ممیزی کامل (دو ایجنت موازی + تحقیق وب):**
- تله‌متری: معماری سالم است (اینترپلینگ ≈۱۷۰ ایندکس، کوئری‌های محدود، regex ماژول‌سطح، timeoutهای ساختاریافته). یافته‌ها متمرکز در event-loop blocking و استارتاپ.
- قابلیت «ساخت عکس» از قبل کامل بود (بک‌اند/وب/ربات/ادمین/سهمیه/تست) — مشکل فقط کلید/مدل بود.

**رفع‌شده‌ها:**
1. P1 — bootstrap استارتاپ (۲s → پس‌زمینه با retry؛ ایندکس‌ها دیگر نیمه‌کاره نمی‌مانند) `backend/api/main.py`
2. P1 — I/O دیسک ریدر (fsync/خواندن ۲۰MB) از event loop به thread `backend/services/storage.py`
3. Live 401 — پیام‌های خام provider از کاربر پنهان شد (پرستیژ) + کلیدهای مرده بعد از ۳ شکست auth، ۲۴ ساعت قرنطینه
4. آداپتورهای تصویر: **flow** (useapi.net، POST /images همگام) و **web2api** (پل سلف‌هاست WebAI2API، SSE + استخراج تصویر) + پنل ادمین + ۱۴ تست
5. پرامپت سیستمی هوشیار آزادتر شد (بدون موعظه، هر موضوعی، آگاه از حافظه، بدون افشای provider)

## فاز ۱ — بردهای سریع P2 (نیم‌روز)

| کار | فایل | اثر |
|---|---|---|
| timeout برای fetch کلاینت | `apps/student/src/lib/api.ts` | صفحه‌ها ابدأ loading نمی‌مانند |
| revoke blob-URL های تصویر چت | `AiChatScreen.tsx`, `EmbeddedAiStudyPanel.tsx` | نشت حافظه جلسه |
| LRU ویس‌ها (۲۰ آیتم) | `VoiceNotes.tsx` | نشت حافظه ریدر |
| TTL/سقف حجم کش swr | `swr.ts` | sessionStorage سالم |
| اعلان‌ها با safe_send + pacing | `backend/bot/resources.py`, `search.py` | هیچ اعلانی گم نمی‌شود |
| outbox بولک + pacing ۲۵/s | `backend/bot/bot.py:612-871` | برویدکست سریع‌تر |
| export/backup به thread | `bot.py:664,1196`, `backup.py:746` | loop قفل نمی‌شود |
| ایندکس login (username_lower/student_id) | `web_login.py` + core.py | لاگین بدون COLLSCAN |
| N+1 نمرات | `content_admin.py:764` | یک کوئری batch |

## فاز ۲ — خط لولهٔ محتوا (بزرگ‌ترین برد سرعتی)

- **کش دیسکی صفحات WebP**: الان فقط RAM است (`readerPageCache`)؛ صفحات رندرشدهٔ واترمارک‌شده روی دیسک هم کش شوند (storage._page_path از قبل هست) + single-flight per page + LRU حجمی با env `CACHE_MAX_GB`.
- **Server-Timing + تله‌متری فایل**: لاگ cache hit/TTFB/سرعت روی مسیر صفحه/مدیا.
- **پاورپوینت → PDF**: تبدیل یک‌باره LibreOffice headless با صف job و کش.
- **mp4 faststart**: جاب پس‌زمینه برای moov ابتدای فایل (`ffmpeg -movflags +faststart -c copy`).
- **پیش‌گرم**: جزوه‌های پرمصرف در idle از تلگرام کش شوند (الگوی موجود idle-warm ریدر به سرور منتقل شود).

## فاز ۳ — نشست بدون انقضا ✅ (بررسی ۲۰۲۶-۱۱-۲۹ — از قبل سالم، تغییری لازم نبود)

نتیجهٔ ممیزی در کد:
- نشست وب **۳۰ روزه و sliding** است (`web_auth.py:SESSION_TTL_DAYS=30`، `auth.py:_slide_web_user_session` هر درخواست، حداکثر هر ۱ ساعت یکبار expires_at جلو رانده میشود). کوکی httpOnly همان دامنه است ⇒ وسط مطالعهٔ ۳ ساعته منقضی نمیشود.
- مینیاپ: `initData` فقط یکبار با **نشست ۳۰روزهٔ مستقل** عوض میشود (`web_auth.py:716+`) ⇒ خطای معروف «۱ ساعت ⇒ رفرش کن» از قبل رفع شده است.
- لینک مدیا ۶ ساعته (`telegram_send.py:PREVIEW_TTL_SEC`) + silent refresh ۲ دقیقه قبل از انقضا در ریدر/پلیر (`ProtectedReaderView.tsx`, `ReaderScreen.tsx:MEDIA_REFRESH_LEAD_MS=120_000`)؛ صفحهٔ 401 دوباره مانیفست میگیرد و همان صفحه را بیصدا عوض میکند.
- 401 از هر API فقط بنر غیرمسدودکننده نشان میدهد (`session.tsx:onSessionExpired`) — ریدر/پلیر از صفحه بیرون نمیرود.
- احراز مدیا از طریق همان کوکی نشست همدامنه است؛ URL تلگرام/توکن ربات هرگز به کلاینت نمیرسد (DRM واترمارک حفظ شد).

> بنابراین فاز ۴ (نشست) جای کار اضافی ندارد؛ تغییر در اینجا فقط ریسک میآورد. در صورت بروز مجدد «رفرش کن»، لاگ `session_expired` + request_id را بررسی کن، نه معماری نشست را.

## فاز ۴ — مغز یکپارچهٔ هوشیار (tool calling + حافظه)

- **gateway واحد** `backend/services/ai_gateway.py`: همهٔ فراخوانی‌های Gemini از آن؛ key-pool با cooldown/quarantine (موجود) + fallback زنجیره‌ای مدل‌ها + شمارش سهمیه per-tool.
- **system prompt**: نسخه‌بندی‌شده در DB + rollback از پنل ادمین.
- **tools**: web_search (grounding با fallback)، create_note (خط تولید جزوهٔ موجود)، create_exam (structured output + بانک سؤال)، generate_image (آداپتورهای همین commit)، tts (موجود)، summarize_file، memory tools.
- **حافظهٔ هر کاربر**: collection `user_memories` (حقیقت کوتاه + دسته + اهمیت) + خلاصهٔ rolling؛ استخراج با Flash-Lite در پس‌زمینه؛ بازیابی recency+keyword (embedding بعداً)؛ صفحهٔ «حافظهٔ هوشیار» در وب‌اپ + `/memory` در ربات.
- **UI**: حذف دکمه‌های جداگانهٔ عکس‌ساز/آزمون‌ساز بعد از کارکردن toolها (اول مخفی، بعد حذف)؛ خروجی‌ها به‌صورت کارت داخل چت + quick replies.
- **Live**: toolها + حافظه در تماس صوتی؛ transcript در تاریخچه.

## فاز ۵ — پایداری/سنجش

- متریک ساده در پنل ادمین: cache-hit ratio، میانگین TTFB، 429ها، پرمصرف‌ترین toolها.
- چک‌لیست تست دستی هر فاز (باز کردن PDF بزرگ، پرش به آخر، seek ویدیو، شبیه‌سازی انقضای access، قطع شبکه، باز شدن هم‌زمان یک فایل).

## نکته‌های ثابت

- کلیدهای Gemini فقط در vault ادمین یا `.env` سرور (هرگز کامیت/سورس/مستند).
- سقف رایگان گوگل per-project است نه per-key — کلیدهای اضافیِ یک پروژه سهمیه اضافه نمی‌دهند.
- مدل‌ها hardcode نشوند (پنل ادمین + اعتبارسنجی ListModels).
- حریم خصوصی: در سطح رایگان گوگل ممکن است داده برای بهبود محصول استفاده شود — در تنظیمات هوشیار ذکر شود.
