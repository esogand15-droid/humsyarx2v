# 🔍 AUDIT — پروژهٔ هامزیار (2026-11-29)

> مبتنی بر دو ممیزی موازی همهٔ ریپو + تحقیق وب. هر مورد: شدت / فایل:خط / توضیح / راه‌حل / برآورد.
> موارد تیک‌خرده ✅ در همین سشن رفع و push شده‌اند.

## رتبه‌بندی شدت: 🔴 بحرانی | 🟠 مهم | 🟡 جزئی

## ۱) Async و بلاک‌شدن

| # | شدت | فایل:خط | توضیح | راه‌حل | برآورد |
|---|---|---|---|---|---|
| A1 | 🟠 | `backend/services/storage.py:163-230` | خواندن/نوشتن + fsync چند-مگابایتی داخل متدهای async → توقف event loop در اولین باز شدن PDF | to_thread | ۱ ساعت |
| A2 | 🟠 | `backend/bot/bot.py:664,1196`, `backend/services/backup.py:746` | ساخت Excel، رمزنگاری بکاپ ۴۸MB، gzip کل DB — همگی sync روی loop ربات | asyncio.to_thread | ۲ ساعت |
| A3 | 🟡 | `backend/database/core.py:3544` | گزارش هفتگی با join در پایتون روی ۵۰۰۰+ سند | aggregation $lookup | ۳ ساعت |

✅ A1 رفع شد (881760c). A2/A3 → فاز ۱ roadmap.

## ۲) MongoDB

| # | شدت | فایل:خط | توضیح | راه‌حل | برآورد |
|---|---|---|---|---|---|
| B1 | 🔴 | `backend/api/main.py:86-97` | bootstrap ایندکس‌ها با سقف ۲ ثانیه؛ وسط‌راه لغو و بدون retry → ایندکس/یونیک غیبی | پس‌زمینه با timeout سخاوتمندانه + retry | ۲ ساعت |
| B2 | 🟠 | `web_login.py:110`, `web_auth.py:797` | لاگین با `$regex ^…$ i` روی users.username/student_id بدون ایندکس → COLLSCAN | فیلد نرمال + ایندکس یکتا | ۳ ساعت |
| B3 | 🟠 | `content_admin.py:764` | N+1 با get_user به‌ازای هر ردیف نمره | get_users_by_ids موجود | ۳۰ دقیقه |
| B4 | 🟡 | `web_exam.py:47-55` | کالکشن question_bookmarks بدون ایندکس/تعریف | ایندکس یا حذف | ۳۰ دقیقه |
| B5 | 🟡 | `web_admin.py:1801` | to_list(100000) برای پاکسازی داده | حذف pipeline-driven | ۱ ساعت |

✅ B1 رفع شد (881760c). بقیه → فاز ۱.

## ۳) خط لولهٔ فایل تلگرام → سرور → دانشجو

وضعیت موجود (سالم): MTProto streamer برای >۲۰MB، صفحات WebP واترمارک‌شده، کش RAM، prefetch همسایه‌ها، silent refresh لینک ۲ دقیقه قبل از انقضا، SSE بدون gzip.

| # | شدت | توضیح | راه‌حل | برآورد |
|---|---|---|---|---|
| C1 | 🟠 | صفحات رندرشده فقط در RAM؛ ری‌استارت = رندر مجدد همه | کش دیسکی صفحات (مسیر storage._page_path هست) + single-flight + LRU حجمی env | ۴ ساعت |
| C2 | 🟠 | تله‌متری وجود ندارد؛ کندی قابل اندازه‌گیری نیست | Server-Timing + لاگ cache-hit/TTFB/سرعت | ۲ ساعت |
| C3 | 🟡 | pptx هر بار کلاینت‌ساید رندر می‌شود | تبدیل یک‌باره LibreOffice + کش + صف job | ۶ ساعت |
| C4 | 🟡 | mp4 بدون faststart ممکن است دیر پخش شود | جاب `ffmpeg -movflags +faststart -c copy` | ۲ ساعت |
| C5 | 🟡 | پیش‌گرم جزوه‌های پرمصرف نیست | جاب idle-warm سرور سمت تلگرام | ۳ ساعت |

## ۴) نشست/توکن

| # | شدت | توضیح | راه‌حل | برآورد |
|---|---|---|---|---|
| D1 | 🔴 | حس کاربر: وسط مطالعهٔ طولانی نیاز به refresh؛ لینک view-url شورت‌عمر است (auto-refresh موجود، ولی تجربه در برخی نقاط مثل iframe/گالری کامل نیست) | access کوتاه + refresh rotating در cookie + sliding + interceptor 401→refresh→retry + پیش‌تمدید بر اساس exp | ۶ ساعت |
| D2 | 🟠 | مدیا وابسته به توکن در URL → کش مرورگر باطل می‌شود | احراز مدیا با cookie نشست (هم‌دامنه) | ۴ ساعت |

## ۵) استقرار

| # | شدت | توضیح | راه‌حل | برآورد |
|---|---|---|---|---|
| E1 | 🟡 | healthcheck/deep موجود؛ retry bootstrap جدید پس‌زمینه‌ای است — health باید `background_bootstrap` را نشان دهد و بعد از اتمام ready شود | کوچک | ۳۰ دقیقه |
| E2 | 🟡 | تعداد worker uvicorn و keep-alive nginx برای مدیا/پخش | کانفیگ Cloady | ۱ ساعت |

## ۶) ربات

| # | شدت | فایل | توضیح | راه‌حل |
|---|---|---|---|---|
| F1 | 🟠 | `backend/bot/resources.py:216`, `search.py:88` | حلقهٔ اعلان با send_message خام + except خاموش → گم‌شدن اعلان‌ها روی 429 | safe_send + pacing ~25/s |
| F2 | 🟠 | `backend/bot/bot.py:612-871` | outbox: ۵ await DB به‌ازای هر گیرنده، بدون pacing | inbox_add_many + throttle + یک refresh per cycle |
| F3 | 🟡 | `bot.py:893-924` | انقضای اشتراک بدون pacing | از outbox استفاده کند |

## ۷) فرانت

| # | شدت | فایل | توضیح | راه‌حل |
|---|---|---|---|---|
| G1 | 🟠 | `AiChatScreen.tsx:284`, `EmbeddedAiStudyPanel.tsx:158` | blob-URL تصاویر چت revoke نمی‌شود | revoke در unmount/prune |
| G2 | 🟠 | `api.ts:81-93` | fetch بدون timeout/abort | AbortSignal.timeout(15s) → خطای offline |
| G3 | 🟡 | `VoiceNotes.tsx:40-63` | کش بلاک ویس بی‌کران | LRU ۲۰تایی |
| G4 | 🟡 | `swr.ts` | بدون TTL/سقف حجم | TTL + گارد ۲۵۶KB |
| G5 | 🟡 | باندل | CSS سراسری ۱۷۹KB در first paint | جداسازی CSS صفحه‌ها |

## ۸) امنیت

- ✅ سالم: initData HMAC، rate limit، DRM واترمارک، vault رمز، صفر کلید در سورس، key failover با cooldown/quarantine جدید.
- 🟡 G2 (timeout) ضمنی امنیتی است (DoS با هنگ). CORS فعلی درست است.
- 🟡 کلیدهای AI Studio مرده/سالم فقط از vault ادمین یا .env سرور — هرگز در گیت (رعایت شد؛ کلیدهای کاربر فقط در .env محلی).

## ۹) نیمه‌کاره‌ها و کد مرده

- **ساخت عکس هوشیار**: واقعاً کامل بود (بک‌اند/وب `/ai/image`/ربات/ادمین/سهمیه/تست)؛ «ناقص» بودنش از کلید/مدل بود، نه کد. ✅ حالا دو provider جدید هم دارد: `flow` (useapi.net) و `web2api` (پل سلف‌هاست) + پنل ادمین + ۱۴ تست (3e731f7).
- pdf.js/TextLayer: کد مردهٔ شناخته‌شده (DRM صفحه‌محور جایگزین شده) — حذف در فاز پاکسازی.
- ✅ مسیر تکراری schedule (PATCH/DELETE دوبار ثبت) — رفع شد (a296d7d).
- ✅ تست گارد StickyNote/ThumbnailDrawer با قراردادهای جدید هم‌تراز شد.

## پلن اجرایی مرحله‌ای (اولویت)

1. ✅ **فاز ۰**: رفع P1 (A1, B1) + تصویرساز (providerهای flow/web2api) + پرستیژ Live + پرامپت آزادتر.
2. **فاز ۱ (این سشن)**: تصویرساز ناهمزمان — `image_jobs` + گالری + فایل پایدار + بررسی سلامت useapi + ارتقای پرامپت فارسی→انگلیسی + semaphore هم‌زمانی + دکمه‌های ربات.
3. **فاز ۲**: بردهای سریع P2 (A2, B2, B3, F1-F2, G1-G4) — یک روز.
4. **فاز ۳**: خط لولهٔ مدیا (C1-C5) — کش دیسک + تله‌متری.
5. **فاز ۴**: نشست بدون انقضا (D1, D2).
6. **فاز ۵**: مغز هوشیار — gateway + tool calling + حافظهٔ کاربر + حذف دکمه‌های جداگانه.
