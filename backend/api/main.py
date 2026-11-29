"""🏥 هامزیار Mini App — FastAPI Backend v2.0"""
import asyncio
import logging
import os
import re
import time
import uuid
from datetime import datetime, timezone
from contextlib import asynccontextmanager

import mimetypes
from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("font/woff", ".woff")
mimetypes.add_type("font/ttf", ".ttf")

from backend.api.routers import (
    academic_admin,
    admin_panel,
    ai,
    ai_management,
    client_errors,
    content_admin,
    dashboard,
    faq,
    global_search,
    grades,
    notifications,
    payment_gateway,
    profile,
    questions,
    rbac,
    referral,
    references,
    registration,
    reports,
    resources,
    ring_admin,
    schedule,
    subscription,
    subscription_management,
    tickets,
    url_import,
    web_admin,
    web_exam,
    web_ink,
    web_lecture,
    web_library,
    web_quiz,
    web_reader,
    me_bridge,
    web_auth,
    web_login,
    web_student,
)
from backend.api.auth import get_current_user
from backend.database.database import db
from backend.core.request_context import current_request_id
from backend.core.time_utils import now_utc
# 🛡 W1 — rate limiter (optional, env RATE_LIMIT_ENABLED=1)
try:
    from backend.api.rate_limit import check_global as _rl_check_global
except Exception:
    _rl_check_global = None


_BOOTSTRAP_STATE = {"ready": False, "steps": {}, "started_at": None}


@asynccontextmanager
async def lifespan(app: FastAPI):
    _BOOTSTRAP_STATE["started_at"] = now_utc().isoformat()
    # 🚀 WAVE2 — warm shared http client at startup (pool ready before first request)
    try:
        from backend.services.http_client import get_shared_client
        await get_shared_client()
    except Exception: pass
    # C5 (AUDIT): warm the MTProto client in the background so the first
    # >20MB lecture video does not pay login/handshake latency.
    # ⚡ OOM (2026-11-29): پیشفرض به ۰ تغییر کرد. راهاندازی.client MTProto
    # (Kurigram/Pyrogram با in_memory=True) در کنار بوت ربات و ۱۹۲ ایندکس،
    # در دیپلوی قبل به SIGKILL (code 137) انجامید. با MEDIA_MTPROTO_WARMUP=1
    # میشود دوباره روشنش کرد؛ سرویس ویدیو هنوز موقع نیاز client را میسازد.
    if os.getenv("MEDIA_MTPROTO_WARMUP", "0") == "1":
        async def _warm_mtproto():
            try:
                if os.getenv("MEDIA_MTPROTO_ENABLED", "1") == "0":
                    return
                from backend.services.telegram_downloader import get_mtproto_downloader_client
                await get_mtproto_downloader_client()
                _BOOTSTRAP_STATE.setdefault("steps", {})["mtproto_warmup"] = {"ok": True}
            except Exception as _we:
                _BOOTSTRAP_STATE.setdefault("steps", {})["mtproto_warmup"] = {
                    "ok": False, "error": type(_we).__name__}

        asyncio.create_task(_warm_mtproto())
    # 🌊 W3 — migrations + indexes.
    # 🔴 perf-P1: قبلاً با wait_for(2.0) اجرا میشد — ساخت ~۱۷۰ ایندکس در
    # دیپلوی واقعی خیلی بیشتر از ۲ ثانیه طول میکشد؛ work وسطراح cancel و
    # هیچوقت retry نمیشد (ایندکس/یونیک غیبی!). حالا: سقف سخاوتمندانه و
    # تلاش مجدد بهصورت background task بدون بلاککردن بالا آمدن سرور.
    # ⚡ OOM (2026-11-29): bootstrap فقط یکبار اجرا شود. قبلاً وقتی تلاش ۸ثانیهای
    # timeout میخورد، یک task تازه کل bootstrap (شامل ۱۹۲ ایندکس + migrationها)
    # را دوباره اجرا میکرد و دو بسته باعث فشار حافظه/CPU موقع بوت میشدند.
    async def _bootstrap_deferred() -> None:
        try:
            from backend.database.migrations import run_migrations
            await asyncio.wait_for(run_migrations(db), timeout=120.0)
            _BOOTSTRAP_STATE.setdefault("steps", {})["migrations"] = {"ok": True}
        except Exception as _e:
            _BOOTSTRAP_STATE.setdefault("steps", {})["migrations"] = {"ok": False, "error": str(_e)}
        try:
            shared, question_indexes = await asyncio.wait_for(
                asyncio.gather(
                    db.bootstrap_shared(),
                    questions.ensure_indexes(),
                    return_exceptions=True,
                ),
                timeout=180.0,
            )
        except (asyncio.TimeoutError, Exception) as _boot_err:
            shared = _boot_err
            question_indexes = _boot_err
        if isinstance(shared, BaseException):
            _BOOTSTRAP_STATE.update({"ready": False, "error": f"{type(shared).__name__}: {shared}"})
        else:
            _BOOTSTRAP_STATE.update(shared)
        if isinstance(question_indexes, BaseException):
            _BOOTSTRAP_STATE["ready"] = False
            _BOOTSTRAP_STATE.setdefault("steps", {})["question_indexes"] = {
                "ok": False, "error": f"{type(question_indexes).__name__}: {question_indexes}"
            }
        else:
            _BOOTSTRAP_STATE.setdefault("steps", {})["question_indexes"] = {"ok": True}

    _bootstrap_task = asyncio.create_task(_bootstrap_deferred())
    try:
        await asyncio.wait_for(asyncio.shield(_bootstrap_task), timeout=8.0)
    except (asyncio.TimeoutError, Exception):
        _BOOTSTRAP_STATE["ready"] = False
        _BOOTSTRAP_STATE["background_bootstrap"] = True
    # 🔴 FIX-R1 (مورد ۲) — بستن اجراهای اعلانیِ «running» مانده از
    # پروسه‌های قبلی؛ idempotent.
    try:
        await asyncio.wait_for(db.notif_runs_close_stale(max_age_hours=2), timeout=1.0)
    except Exception:
        pass

    # 📥 URL-Import — §82: jobهای نیمه‌کاره‌ی پیش از restart علامت‌گذاری
    try:
        import backend.services.url_import_service as _uis
        _BOOTSTRAP_STATE.setdefault("steps", {})["url_import_recover"] = {
            "ok": True, "recovered": await asyncio.wait_for(_uis.recover_stale_jobs(), timeout=1.0)}
    except Exception as exc:  # pragma: no cover
        _BOOTSTRAP_STATE.setdefault("steps", {})["url_import_recover"] = {
            "ok": False, "error": str(exc)}

    yield

    # 🌊 W3 — graceful: shared http client + cancel pending tasks
    try:
        from backend.services.http_client import aclose_shared_client
        await aclose_shared_client()
    except Exception: pass
    # 🎬 MTProto singleton also belongs to this process: close it on API
    # shutdown even when the bot process is not running. Idempotent.
    try:
        from backend.services.telegram_downloader import stop_mtproto_downloader_client
        await stop_mtproto_downloader_client()
    except Exception: pass
    # allow in-flight requests to finish (best-effort 2s)
    try:
        await asyncio.sleep(0.1)
    except: pass
    try:
        db.client.close()
    except: pass


# 🛡 W4/SEC-01 — مستندات تعاملی API به‌صورت پیش‌فرض بسته است؛ اسکیمای
# اندپوینت‌های ادمین نباید عمومی باشد. برای بازکردن در dev:
# API_DOCS_ENABLED=1
_DOCS_ON = (os.getenv("API_DOCS_ENABLED", "0").strip().lower()
            in ("1", "true", "yes", "on"))

app = FastAPI(
    title="Humsyar API",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs" if _DOCS_ON else None,
    redoc_url="/redoc" if _DOCS_ON else None,
    openapi_url="/openapi.json" if _DOCS_ON else None,
)

#: مبنای محاسبه‌ی uptime برای /api/health — در زمان import تنظیم می‌شود.
#: (monotonic: تحت تأثیر پرش ساعت سیستم/NTP قرار نمی‌گیرد.)
_APP_STARTED_MONO = time.monotonic()

_api_logger = logging.getLogger("api")

#: 🛡 AUDIT-R3 — کرانه‌ی هدر Range (PYSEC-2026-1942 / CVE-2025-…):
#: ستاره‌ت 0.41.x که FastAPI این ریپو روی آن قفل است، پارس/ادغام چندrange
#: را O(n²) انجام می‌دهد و StaticFiles (اسناد frontend/webadmin که همین‌جا
#: mount شده‌اند) با یک هدرِ ساخته‌شده می‌تواند CPU یک ورکر را قفل کند.
#: راه‌حل اصلی ارتقای starlette است (در گزارش §۶۷)، ولی تا آن زمان این
#: میان‌افزار بی‌خطرِ ۸ خطی، درخواست‌های چندتاییِ غیرمعمول را رد می‌کند.
#: مرورگرها برای تماشای ویدیو/دانلود تک‌range می‌فرستند ⇒ رفتار عادی تغییر
#: نمی‌کند؛ فقط الگوی آلوده (۱۶+ بازه یا رشته‌ی خیلی بلند) رد می‌شود.
_RANGE_MAX_INTERVALS = 16
_RANGE_MAX_LEN = 512


def _raw_path(request) -> str:
    """مسیر خام درخواست از `scope` — **نه** مسیرِ بازسازی‌شده‌ی `request.url`.

    🛡 AUDIT-R4 (PYSEC-2026-161 و PYSEC-2026-248، starlette 0.41.3): در این
    نسخه `request.url` را از `Host` + path بازسازی و دوباره پارس می‌کند، پس
    با `Host: x/evil?y=` مقدار مسیرِ بازسازی‌شده با مسیری که واقعاً route
    شده فرق می‌کند. هر تصمیم امنیتی که به `.startswith('/admin')` وابسته باشد
    (هدرهای CSP/X-Frame-Options و کش اsets) با آن مقدار گمراه‌شونده است؛
    `scope["path"]` همان مقداری است که FastAPI برای مسیریابی استفاده کرده.
    """
    try:
        return request.scope.get("path") or ""
    except Exception:                                  # pragma: no cover
        return ""


@app.middleware("http")
async def _bound_range_header(request, call_next):
    rng = request.headers.get("range")
    if rng and rng.startswith("bytes="):
        spec = rng[len("bytes="):]
        if len(spec) > _RANGE_MAX_LEN or spec.count(",") + 1 > _RANGE_MAX_INTERVALS:
            from starlette.responses import PlainTextResponse

            return PlainTextResponse("range too broad", status_code=416,
                                     headers={"Content-Range": "*"})
    return await call_next(request)


@app.middleware("http")
async def request_context_and_safe_errors(request: Request, call_next):
    """Request ID برای ردیابی و پاسخ انسانی برای exceptionهای کنترل‌نشده.

    HTTPExceptionهای معتبر همچنان توسط FastAPI با status/detail اصلی مدیریت
    می‌شوند؛ فقط crashهای واقعی از نمایش traceback/500 خام به کاربر جلوگیری می‌کنند.
    """
    started = time.perf_counter()
    supplied = (request.headers.get("x-request-id") or "").strip()
    if supplied and re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", supplied):
        request_id = supplied
    else:
        # 🆕 Audit Refactor §10 — HY-YYYYMMDD-XXXXXX برای قابلیت جستجو/مرتب‌سازی
        try:
            from backend.core.time_utils import now_tehran
            today = now_tehran().strftime("%Y%m%d")
        except Exception:
            from datetime import datetime, timezone
            today = datetime.now(timezone.utc).strftime("%Y%m%d")
        request_id = f"HY-{today}-{uuid.uuid4().hex[:6].upper()}"
    token = current_request_id.set(request_id)
    try:
        try:
            response = await call_next(request)
        except Exception:
            _api_logger.exception("unhandled API error request_id=%s path=%s",
                                  request_id, _raw_path(request))
            response = JSONResponse(
                status_code=500,
                content={"detail": "internal_error", "error_id": request_id},
            )
        response.headers["X-Request-ID"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        # C2 (AUDIT): Server-Timing on media/reader routes so TTFB is visible
        # in DevTools without adding per-endpoint instrumentation.
        _timed_path = _raw_path(request)
        if _timed_path.startswith(("/api/web/reader/", "/api/web/library/",
                                   "/api/resources/preview", "/api/references/preview")):
            _dur = round((time.perf_counter() - started) * 1000, 1)
            response.headers["Server-Timing"] = f"total;dur={_dur}"
        if _raw_path(request).startswith("/api/web-admin/"):
            route_template = getattr(request.scope.get("route"), "path", "")
            route = route_template or re.sub(r"/(?:(?:[0-9]+)|(?:[0-9a-fA-F]{24}))(?=/|$)", "/:id", _raw_path(request))
            metric = {"at": now_utc(), "route": route[:180], "method": request.method,
                      "status": int(response.status_code),
                      "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                      "request_id": request_id}
            async def persist_metric():
                try:
                    await db.wa_api_metrics.insert_one(metric)
                except Exception as _me:
                    # 🛡 AUDIT-§۲۰ — دیگر «pass» بی‌صدا نیست: شکستِ نوشتن متریک
                    # دیده می‌شود، ولی هرگز درخواست کاربر را نمی‌شکند.
                    _api_logger.debug("wa_api_metrics insert failed: %s", _me)
            # 🛡 AUDIT-M1 — تسک با مرجع و لاگ خطا
            from backend.bot.utils import spawn_bg
            spawn_bg(persist_metric(), 'wa_api_metric')
        # 🌊 W5/REL-03 — شمارنده‌ی ارزانِ همه‌ی /api/* (درون‌حافظه‌ای؛
        # wa_api_metrics همچنان منبع ماندگار وب‌ادمین است)
        try:
            from backend.api.api_counters import record as _api_count
            _p = _raw_path(request)
            if _p.startswith("/api/"):
                _tpl = (getattr(request.scope.get("route"), "path", "")
                        or re.sub(r"/(?:(?:[0-9]+)|(?:[0-9a-fA-F]{24}))(?=/|$)",
                                  "/:id", _p))
                _api_count(request.method, _tpl,
                           int(response.status_code), request_id)
        except Exception:
            pass
        return response
    finally:
        current_request_id.reset(token)


# ──────────────────────────────────────────────────────────
#  🚂 مهاجرت Railway — CORS
#
#  وباپ و API حالا روی *یک origin* هستند (/student/ و /api/* روی
#  همان دامنه)، پس مرورگر اصلاً preflight نمی‌فرستد و CORS در
#  production عملاً بی‌مصرف است. با این حال آن را حذف نمی‌کنیم:
#  ممکن است یک دامنه‌ی سفارشی/موقت یا کلاینت خارجی در میانه باشد.
#
#  🔧 اصلاح یک باگ واقعی: WEBAPP_URL آدرس *صفحه* است
#     (مثلاً https://example.com/app — مسیر مینی‌اپ)
#  ولی CORS به *origin* نیاز دارد (https://example.com). گذاشتن
#  مقدار کامل داخل allow_origins یعنی هیچ‌وقت match نمی‌شود و
#  همه‌ی درخواست‌های CORS‌دار رد می‌شدند. پس مبدأ parse می‌شود.
#
#  سازگاری عقب‌رو: WEBAPP_URL می‌تواند لیست جداشده با کاما باشد؛
#  مقدار تنظیم‌نشده همچنان "*" است (رفتار قبلی).
# ──────────────────────────────────────────────────────────
def _cors_origins(raw: str) -> list[str]:
    """از هر ورودی، فقط «scheme://host[:port]» را بیرون می‌کشد."""
    from urllib.parse import urlsplit

    out: list[str] = []
    for item in (raw or "").split(","):
        item = item.strip().rstrip("/")
        if not item:
            continue
        if item == "*":
            return ["*"]
        # host خام بدون scheme (مثلاً humsyar.ir/student)
        candidate = item if "://" in item else f"https://{item}"
        parts = urlsplit(candidate)
        if not parts.netloc:
            continue
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in out:
            out.append(origin)
    return out or ["*"]


WEBAPP_URL = os.getenv(
    "WEBAPP_URL",
    "*",
)

_CORS_ALLOW_CREDENTIALS = os.getenv("CORS_ALLOW_CREDENTIALS", "true").strip().lower() not in (
    "0", "false", "no", "off",
)
_CORS_ORIGINS = _cors_origins(WEBAPP_URL)
# با allow_credentials=True، فرستادن "*" از نظر مرورگر نامعتبر است؛
# در همان حالت فقط originهای صریح مجازند.
if _CORS_ORIGINS == ["*"] and _CORS_ALLOW_CREDENTIALS:
    _local_dev = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:4173"]
    _CORS_ORIGINS = _local_dev  # فقط dev؛ production با WEBAPP_URL صریح کار می‌کند

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=_CORS_ALLOW_CREDENTIALS,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 🛡🌊 WA2.9 — سربرگ‌های امنیتی (افزایشی؛ هیچ پاسخ/رفتار فعلی تغییر نمی‌کند):
# برای همه‌ی مسیر‌ها nosniff/no-referrer-safe؛ CSP سخت‌گیر فقط روی /admin
# (SPA وب‌ادمین) اعمال می‌شود تا مینی‌اپ/وب‌هوک‌های دیگر دست‌نخورده بمانند.
@app.middleware("http")
async def _wa2_security_headers(request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    try:
        path = _raw_path(request)   # 🛡 AUDIT-R4 — مسیر خام (ضدِ Host-header confusion)
    except Exception:
        path = ""
    if path.startswith("/admin"):
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; font-src 'self' data:; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
    return resp


# 🗜 موج ۴.۶۰ — فشرده‌سازی پاسخ‌های JSON بزرگ؛
# payloadهای چند‌ده‌KB (لیست کاربران/رسیدها/آمار)
# روی شبکه‌ی موبایل محسوس کوچک‌تر و سریع‌تر می‌شوند.
# فقط بالای ۱KB — پاسخ‌های کوچک سربار نمی‌گیرند.
# 🎬 استریم ویدیو/ویس (Range/206) هرگز فشرده نمیشود: gzip هدر
# Content-Length را حذف میکند و seek در پلیر میشکند.
#
# ⚡ PERF (2026-11-29): داراییهای استاتیک (JS/CSS/فونت/عکس) دیگر در پایتون
# فشرده نمیشوند. دلیل: تک-worker uvicorn در کانتینر ۱.۲CPU با gzip سطح ۹
# روی ~1.6MB دارایی در هر بار بارگذاری صفحه، event-loop را اشباع میکرد و
# حتی /api/health (که خودش حافظهای است) پشت صف ۱–۲ ثانیهای میماند. فشردهسازی
# داراییها ذاتاً تکراری است (هر بازدید دوباره همان فایلها فشرده میشد) و باید
# در لبه (nginx/Caddy) یا بصورت precompressed سرو شود، نه در Python.
# فرمتهای ازپیشفشرده (.woff2/.webp/.png/.jpg)ASCII نیستند و gzip کردنشان
# فقط CPU میسوزاند بدون کاهش حجم قابلتوجه.
class _MediaAwareGZip(GZipMiddleware):
    # مسیرهایی که نباید در پایتون فشرده شوند.
    _SKIP_PREFIXES = (
        "/api/health",
        "/api/assets/",
        "/student/assets/",
        "/app/assets/",
        "/admin/assets/",
        "/pwa/assets/",
        "/landing-assets/",
        "/app/landing-assets/",
        "/fonts/",
        "/icons/",
        "/brand/",
        "/favicon",
    )
    _SKIP_SUFFIXES = (
        ".js", ".css", ".woff", ".woff2", ".ttf", ".otf",
        ".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".ico", ".svg",
        ".webmanifest",
    )

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            path = scope.get("path") or ""
            has_range = any(k == b"range" for k, _v in scope.get("headers") or [])
            # SSE (پاسخ زندهٔ هوشیار) هرگز فشرده نمیشود: gzip توکنها را تا پر شدن بافر نگه میدارد
            # و پاسخ بهجای جریان کلمهبهکلمه تکهمتکه میرسد (Starlette 0.41 خودش SSE را مستثنا نمیکند).
            wants_sse = any(k == b"accept" and b"text/event-stream" in v for k, v in scope.get("headers") or [])
            if (
                has_range
                or wants_sse
                or "/preview/" in path
                or path.endswith("/stream")
                or path.startswith(self._SKIP_PREFIXES)
                or path.lower().endswith(self._SKIP_SUFFIXES)
            ):
                await self.app(scope, receive, send)
                return
        await super().__call__(scope, receive, send)


app.add_middleware(
    _MediaAwareGZip,
    minimum_size=1000,
    # سطح ۴ تقریباً همان نسبت فشردهسازی سطح ۹ را میدهد ولی ۲–۳ برابر سریعتر است.
    compresslevel=4,
)


app.include_router(
    dashboard.router,
    prefix="/api/dashboard",
)

app.include_router(
    client_errors.router,
    prefix="/api",
)

app.include_router(
    questions.router,
    prefix="/api/questions",
)

app.include_router(
    schedule.router,
    prefix="/api/schedule",
)

app.include_router(
    resources.router,
    prefix="/api/resources",
)

app.include_router(
    profile.router,
    prefix="/api/profile",
)

app.include_router(
    notifications.router,
    prefix="/api/notifications",
)

app.include_router(
    references.router,
    prefix="/api/references",
)

app.include_router(
    faq.router,
    prefix="/api/faq",
)

app.include_router(
    tickets.router,
    prefix="/api/tickets",
)

app.include_router(
    referral.router,
    prefix="/api/referral",
)

app.include_router(
    registration.router,
    prefix="/api/auth",
)

app.include_router(
    reports.router,
    prefix="/api/reports",
)

app.include_router(
    grades.router,
    prefix="/api/grades",
)

app.include_router(
    subscription.router,
    prefix="/api/subscription",
)

app.include_router(
    ai.router,
    prefix="/api/ai",
)

app.include_router(
    global_search.router,
    prefix="/api/search",
)

app.include_router(
    subscription_management.router,
    prefix="/api/subscription-admin",
)

app.include_router(
    ai_management.router,
    prefix="/api/ai-admin",
)

app.include_router(
    content_admin.router,
    prefix="/api/content",
)

# 📥 URL-Import — همان prefix محتوا؛ تنها پایپ‌لاین canonical درون‌ریزی
app.include_router(
    url_import.router,
    prefix="/api/content",
)

app.include_router(
    academic_admin.router,
    prefix="/api/academic-admin",
)

app.include_router(
    admin_panel.router,
    prefix="/api/admin",
)

# 🛡 موج RBAC-W1 — مدیریت نقش‌ها/مجوزها (تک‌منبع حقیقت)
# افزایشی خالص: هیچ route قدیمی جابه‌جا/تغییر نکرده است.
app.include_router(
    rbac.router,
    prefix="/api/admin/rbac",
    tags=["rbac"],
)

# 💍 Ring Street — API ادمینِ رینگ استریت (افزودنی خالص؛ هیچ route
# قدیمی جابه‌جا یا تغییر نکرده). همه‌ی اندپوینت‌ها پشت مجوز ring.manage‌اند.
app.include_router(
    ring_admin.router,
    prefix="/api/ring",
    tags=["ring"],
)

# 🖥️ موج WA — Web Admin API (احراز هویت OTP + سشن، داشبورد و اکشن‌های وب)
app.include_router(
    web_admin.router,
    prefix="/api/web-admin",
    tags=["web-admin"],
)

# 🌐 موج P1 — احراز هویت و کلاینت وب دانشجو (افزودنی خالص)
app.include_router(
    web_student.router,
    prefix="/api/web",
    tags=["web-student"],
)

# 📚 موج P2 — کتابخانهٔ وب (فقط خواندن؛ همان هندلرهای مینی‌اپ با
# احراز هویت وب. هیچ منطق محتوایی تازه‌ای این‌جا نیست.)
app.include_router(
    web_library.router,
    prefix="/api/web",
    tags=["web-library"],
)

# 📖 موج P3 — ریدر (آدرس امضاشدهٔ همان پراکسی موجود + پیشرفت مطالعه)
app.include_router(
    web_reader.router,
    prefix="/api/web",
    tags=["web-reader"],
)

# 🌀 موج v3 — پل «داده‌های من» برای مینی‌اپ تلگرام
# (همان کالکشن‌های reading_progress/web_ink_pages، ولی با احراز هویت
#  X-Init-Data؛ برای سه بلوک پروتوتایپ: ادامهٔ مطالعه / یادداشت / هدف هفتگی)
app.include_router(
    me_bridge.router,
    prefix="/api/me",
    tags=["me"],
)

# 📲 ورود وب/PWA — کد اختصاصی، چالش تلگرام، سشن کوکی (hu_session) و پایش نشست‌ها
app.include_router(
    web_auth.router,
    prefix="/api/web-auth",
    tags=["web-auth"],
)

# 🖋 موج P4 — قلم و حاشیه‌نویسی (استروک نرمال‌شده، یک سند برای هر صفحه)
app.include_router(
    web_ink.router,
    prefix="/api/web",
    tags=["web-ink"],
)

# ❓ موج P5 — تمرین بانک سؤال (همان هندلرهای ربات/مینی‌اپ، با ورود وب)
app.include_router(
    web_exam.router,
    prefix="/api/web",
    tags=["web-exam"],
)

app.include_router(
    web_quiz.router,
    prefix="/api/web",
    tags=["web-quiz"],
)

app.include_router(
    web_lecture.router,
    prefix="/api/web",
    tags=["web-lecture"],
)

app.include_router(
    payment_gateway.router,
    prefix="/api",
    tags=["payment-gateway"],
)

# 🩺 موج M1 — هم‌ترازی مسیرهای وب دانشجویی برای داشبورد بالینی، برنامه، نمرات، اشتراک و تیکت‌ها
app.include_router(
    dashboard.router,
    prefix="/api/web/dashboard",
    tags=["web-dashboard"],
)

_web_schedule = APIRouter()
_web_schedule.routes = [
    r for r in schedule.router.routes
    # toggle و PATCH/DELETE تسک از طریق aliasهای web_exam سرو می‌شوند تا دوبار ثبت نشوند
    if getattr(r, "path", "") not in ("/items", "/items/{task_id}/toggle", "/items/{task_id}")
]
app.include_router(
    _web_schedule,
    prefix="/api/web/schedule",
    tags=["web-schedule"],
)

_web_grades = APIRouter()
_web_grades.routes = [
    r for r in grades.router.routes
    if getattr(r, "path", "") != "/summary"
]
app.include_router(
    _web_grades,
    prefix="/api/web/grades",
    tags=["web-grades"],
)

app.include_router(
    subscription.router,
    prefix="/api/web/subscription",
    tags=["web-subscription"],
)

app.include_router(
    tickets.router,
    prefix="/api/web/tickets",
    tags=["web-tickets"],
)

_WEB_SEARCH_GROUP_MAP = {
    "resource": "resources",
    "resources": "resources",
    "question": "questions",
    "questions": "questions",
    "faq": "faqs",
    "faqs": "faqs",
    "schedule": "schedules",
    "schedules": "schedules",
    "subject": "subjects",
    "subjects": "subjects",
    "reference": "books",
    "book": "books",
    "books": "books",
}


@app.get("/api/web/search", tags=["web-search"])
async def web_search(
    q: str = Query(..., min_length=2, max_length=100),
    user=Depends(get_current_user),
):
    """Unified search adapter for the web student client under /api/web."""
    payload = await global_search.search(q=q, user=user)
    grouped: dict[str, list] = {
        "resources": [],
        "questions": [],
        "faqs": [],
        "schedules": [],
        "subjects": [],
        "books": [],
    }
    for item in payload.get("results") or []:
        bucket = _WEB_SEARCH_GROUP_MAP.get(str(item.get("type") or "").lower(), "resources")
        grouped[bucket].append(item)
    return {
        "query": payload.get("query", q),
        "total": payload.get("total", 0),
        "results": grouped,
    }



@app.get("/api/health")
async def health():
    """سلامت سبک — فقط «API پاسخ می‌دهد».

    عمداً ارزان است و هیچ وابستگی بیرونی (Mongo/تلگرام/ربات) را
    نمی‌سنجد: Railway همین endpoint را healthcheck می‌کند و نباید
    با مردن ربات یا کندی Mongo کل سرویس را unhealthy و restart کند.
    تشخیص کامل → /api/health/deep
    """
    return {
        "status": "ok",
        "version": "2.0.0",
        "uptime_s": round(time.monotonic() - _APP_STARTED_MONO, 1),
        "landing": _LANDING_DIST_STATE["built"],
    }


@app.get("/api/health/ready", include_in_schema=False)
async def health_ready():
    """Dependency-aware readiness probe; unlike /api/health it may fail."""
    ready = bool(_BOOTSTRAP_STATE.get("ready"))
    if ready:
        try:
            await db.client.admin.command("ping")
        except Exception:
            ready = False
    payload = {
        "status": "ready" if ready else "not_ready",
        "api": {"ok": True},
        "bootstrap": dict(_BOOTSTRAP_STATE),
    }
    if not ready:
        return JSONResponse(status_code=503, content=payload)
    return payload


@app.get("/api/health/deep", include_in_schema=False)
async def health_deep():
    """دیاگنوستیک کامل برای انسان: API + ربات + Mongo + بیلدها.

    هر بخش مستقل سنجیده می‌شود و خطای یکی بقیه را نمی‌کُشد.
    هرگز به‌عنوان healthcheck استقرار استفاده نشود (کندتر است و
    به فرایند ربات و دیتابیس وابسته است).
    """
    from backend.services.bot_heartbeat import read_heartbeat

    hb = read_heartbeat()

    db_ok = False
    db_ms = None
    db_error = ""
    try:
        t0 = time.perf_counter()
        await db.client.admin.command("ping")
        db_ms = round((time.perf_counter() - t0) * 1000, 1)
        db_ok = True
    except Exception as exc:
        db_error = f"{type(exc).__name__}: {str(exc)[:160]}"

    deep_ok = db_ok and bool(_BOOTSTRAP_STATE.get("ready"))
    return {
        "status": "ok" if deep_ok else "degraded",
        "version": "2.0.0",
        "uptime_s": round(time.monotonic() - _APP_STARTED_MONO, 1),
        "api": {"ok": True, "pid": os.getpid()},
        "bootstrap": dict(_BOOTSTRAP_STATE),
        "bot": {
            "process_ok": _bot_process_ok()[0],
            "process_pid": _bot_process_ok()[1],
            "heartbeat": hb,
            "note": ("heartbeat هیچ‌وقت دیده نشده — آیا bot.py بالا آمده است؟"
                     if not hb.get("seen") else None),
        },
        "mongo": {"ok": db_ok, "ping_ms": db_ms, "error": db_error},
        "landing": dict(_LANDING_DIST_STATE),
        "webadmin": dict(_WEBADMIN_DIST_STATE),
        "routes": _count_api_operations(),
    }


# 📌 خط‌مبنای رگرسیون مسیرها (تعداد عملیات OpenAPI زیر /api).
#
# تاریخچه: ۴۵۰ → ۴۹۴ → ۴۹۷ (DLQ) → ۴۹۸ (reports یک سؤال) → ۵۰۱ (W9).
# 🐞 اصلاحِ موج ۲: کامنت قبلی می‌گفت «tests/test_route_inventory.py آن را
# می‌خواند» ولی آن فایل **در مخزن وجود نداشت** ⇒ گارد مرده بود، عدد در
# ۵۰۱ مانده بود در حالی که واقعیت ۷۱۹ است، و `/api/health/deep` همیشه
# `routes_match_baseline: false` گزارش می‌کرد (هشدار دائمیِ کاذب).
# حالا تست واقعاً وجود دارد و روی هر push اجرا می‌شود.
# هر تغییر عمدیِ سطح API باید این عدد و EXPECTED_OPENAPI_OPERATIONS در
# tests/test_route_inventory.py را هم‌زمان به‌روز کند.
_ROUTE_BASELINE = 801  # 785 +11 تسک‌های بورد برنامه (PATCH/DELETE/…) +1 ink/notebook −2 حذف ثبت دوبارهٔ مسیرهای تسک


def _walk_included_routes(routes, prefix: str = "") -> list:
    """فهرست واقعی (method, path) با بازکردن routerهای تنبل.

    از FastAPI 0.141 به بعد `include_router` دیگر routeها را مسطح
    داخل `app.routes` نمی‌ریزد؛ یک شیء `_IncludedRouter` می‌گذارد که
    `path` آن "?" است و routerِ اصلی را تنبل نگه می‌دارد.

    شمارشِ سطح‌بالا به همین دلیل ۴ می‌داد به‌جای ۵۱۰ — عددی که در
    /api/health/deep نمایش داده می‌شد و کاملاً گمراه‌کننده بود.
    """
    out = []
    for r in routes:
        if type(r).__name__ == "_IncludedRouter":
            ctx = getattr(r, "include_context", None)
            pfx = getattr(ctx, "prefix", "") if ctx else ""
            out += _walk_included_routes(
                getattr(r.original_router, "routes", []),
                prefix + (pfx or ""),
            )
            continue
        path = prefix + (getattr(r, "path", "") or "")
        for m in getattr(r, "methods", None) or []:
            if m not in ("HEAD", "OPTIONS"):
                out.append((m, path))
    return out


def _is_m1_web_alias(path: str) -> bool:
    if path.startswith(("/api/web/dashboard", "/api/web/subscription", "/api/web/tickets")):
        return True
    if path in (
        "/api/web/schedule",
        "/api/web/schedule/course-selections",
        "/api/web/schedule/exams",
        "/api/web/schedule/ical",
        "/api/web/schedule/conflicts",
        "/api/web/grades",
        "/api/web/search",
    ):
        return True
    return False


def _count_api_operations() -> dict:
    """شماریک خط‌مبِ رگرسیون: ۴۵۰ عملیات OpenAPI (بدون گاردهای schema-less).

    دو عدد کنار هم، چون معیارهای متفاوتی‌اند و هر دو مفیدند:
      openapi_operations  — آنچه در /openapi.json مستند شده. این همان
                            خط‌مب مهاجرت است: پیش از تغییرات ۴۵۰ بود و
                            یک مهاجرت معماری نباید این عدد را جابه‌جا کند
      api_route_objects   — تعداد شیء route زیر /api در app.routes
                            (mountهای استاتیک شمرده نمی‌شوند)
    """
    paths = app.openapi()["paths"]
    ops = sum(len([m for m in v if m in
                   ("get", "post", "put", "patch", "delete", "head", "options")])
              for p, v in paths.items() if p.startswith("/api") and not _is_m1_web_alias(p))
    routes = len([p for _, p in _walk_included_routes(app.routes)
                  if p.startswith("/api") and not _is_m1_web_alias(p)])
    return {"openapi_operations": ops, "api_route_objects": routes,
            "baseline_expected": _ROUTE_BASELINE,
            "routes_match_baseline": ops == _ROUTE_BASELINE}


# ──────────────────────────────────────────────────────────
#  🚂 مهاجرت Railway — گارد 404 برای /api/*
#
#  بدون این route، هر مسیر اشتباه زیر /api به دست handlerهای دیگر
#  یا (در صورت اضافه‌شدن catch-all ریشه در آینده) HTML مینی‌اپ
#  می‌افتاد. با این گارد، /api/nope همیشه JSON 404 است — یعنی یک
#  fetch شکست‌خورده هرگز «index.html با status 200» تحویل نمی‌دهد
#  که در فرانت به خطای رمزگشانی JSON منجر می‌شود.
#  include_in_schema=False → تعداد عملیات OpenAPI دست‌نخورده می‌ماند.
# ──────────────────────────────────────────────────────────
@app.api_route(
    "/api/{missing_path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
    include_in_schema=False,
)
async def _api_not_found(missing_path: str, request: Request):
    return JSONResponse(
        status_code=404,
        content={"detail": "not_found", "path": f"/api/{missing_path}"},
    )


# ══════════════════════════════════════════════════════════
#  🚂 مهاجرت Railway — سرو SPAها روی یک سرویس
#
#     /admin/*  → Web Admin           (webadmin/dist)  ← بدون تغییر
#     /api/*    → FastAPI              (routeهای بالاتر همین فایل)
#
#  چرا مینی‌اپ روی ریشه نیست؟
#  مینی‌اپ routeهایی مثل /admin، /admin/users و … دارد. اگر روی ریشه
#  سرو می‌شد، هر ورودی به /admin می‌توانست توسط SPA-fallback مینی‌اپ
#  قورت داده شود و وب‌ادمین عملاً دیده نشود. جدا بودن namespace،
#  تداخل را از ریشه حذف می‌کند.
#
#  ترتیب ثبت (FastAPI از بالا به پایین تطبیق می‌دهد):
#     ۱) همه‌ی routerهای /api          ← هیچ‌وقت SPA نمی‌شوند
#     ۲) گارد 404 برای /api/*           ← بالا تعریف شده
#     ۳) mount /admin                   ← Web Admin، اولویت مطلق
#     ۴) mount /app                     ← فقط پیشوند خودش
#  mount با پیشوند /app هر مسیری جز /app/… را نمی‌گیرد، پس /admin
#  و /api هرگز توسط مینی‌اپ shadow نمی‌شوند.
# ══════════════════════════════════════════════════════════
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.basename(_ROOT) == "backend":
    _ROOT = os.path.dirname(_ROOT)
_WA_DIST = os.path.join(_ROOT, "webadmin", "dist")
#: 🏠 لندینگ (صفحهٔ ریشهٔ دامنه) — بیلد مستقل apps/landing با base=/
_LANDING_DIST = os.path.join(_ROOT, "apps", "landing", "dist")
#: فونت و آیکون مشترک لندینگ، وباپ و PDF. فونتها با مسیر مطلق
#: `/fonts/...` صدا زده میشوند، پس اگر اینها روی ریشه mount نشوند، در
#: production همه ۴۰۴ میشوند و مرورگر بیصدا به فونت سیستم برمیگردد.
_PUBLIC_DIR = os.path.join(_ROOT, "shared-assets")

#: درخواست‌هایی که پسوند فایل دارند، SPA fallback نمی‌گیرند.
#: چرا؟ اگر deploy نیمه‌کاره بماند، درخواست /app/assets/index-<hash>.js
#: که وجود ندارد با fallback به index.html پاسخ داده می‌شد: مرورگر
#: HTML را به‌عنوان JS parse می‌کرد و کاربر «Unexpected token '<'»
#: می‌دید — یعنی یک صفحه‌ی کاملاً خراب، بی‌سرنخ. حالا همان حالت
#: 404 است: شکستِ واضح، و «نگهبان مونت» داخل index.html پیام بازیابی
#: را نشان می‌دهد. با SPA_ASSET_404=0 می‌توان به رفتار قبلی برگشت.
_SPA_ASSET_404 = os.getenv("SPA_ASSET_404", "1").strip().lower() not in ("0", "false", "no", "off")
_EXT_RE = re.compile(r"\.[A-Za-z0-9]{1,8}$")


class _SpaStaticFiles(StaticFiles):
    """StaticFiles با fallback به index.html، اما نه برای فایلِ درخواستی.

    مسیرهای بدون پسوند (= route منطقی SPA) → index.html
    مسیرهای با پسوند (= asset)             → 404 واقعی
    """

    async def get_response(self, path: str, scope):   # noqa: D102
        from starlette.exceptions import HTTPException as StarletteHTTPException
        from starlette.responses import Response as _Resp

        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            if _SPA_ASSET_404 and _EXT_RE.search(path.split("?")[0]):
                raise
            try:
                return await super().get_response("index.html", scope)
            except StarletteHTTPException:
                # index.html هم نیست → بیلد انجام نشده؛ 405 مثل قبل نه، 404 روشن
                return _Resp(status_code=404, content=b"")


def _mount_spa(prefix: str, dist: str, name: str, state: dict) -> bool:
    """اگر بیلد موجود است mount می‌کند؛ در غیر این صورت False."""
    ok = os.path.isdir(dist) and os.path.isfile(os.path.join(dist, "index.html"))
    state["built"] = ok
    state["path"] = os.path.relpath(dist, _ROOT)
    if ok:
        app.mount(prefix, _SpaStaticFiles(directory=dist, html=True), name=name)
    return ok


# ── فونت/آیکون/دارایی‌های استاتیک روی ریشه ─────────────────────────
# عمداً StaticFiles خام (بدون SPA-fallback): مسیر ناموجود باید ۴۰۴
# بدهد، نه index.html.
def _mount_static(prefix: str, directory: str, name: str) -> bool:
    if not os.path.isdir(directory):
        return False
    app.mount(prefix, StaticFiles(directory=directory, html=False), name=name)
    return True


_FONTS_MOUNTED = _mount_static("/fonts", os.path.join(_PUBLIC_DIR, "fonts"), "shared-fonts")
_ICONS_MOUNTED = _mount_static("/icons", os.path.join(_PUBLIC_DIR, "icons"), "shared-icons")
_BRAND_MOUNTED = _mount_static("/brand", os.path.join(_PUBLIC_DIR, "brand"), "shared-brand")

# ── داراییهای لندینگ ────
_LANDING_ASSETS_MOUNTED = _mount_static(
    "/landing-assets", os.path.join(_LANDING_DIST, "landing-assets"), "landing-assets")
_LANDING_DIST_STATE: dict = {"built": False, "path": "apps/landing/dist"}
_LANDING_INDEX = os.path.join(_LANDING_DIST, "index.html")
_LANDING_DIST_STATE["built"] = os.path.isfile(_LANDING_INDEX)

#: وضعیت بیلدها برای /api/health — در زمان import یکبار محاسبه میشود
#: (lsکردنِ dir در هر healthcheck بیمصرف است).
_WEBADMIN_DIST_STATE: dict = {"built": False, "path": "webadmin/dist"}

# اول /admin (تا هیچ اسپای دیگری فرصت تصاحب این پیشوند را پیدا نکند)
_WA_MOUNTED = _mount_spa("/admin", _WA_DIST, "web-admin-spa", _WEBADMIN_DIST_STATE)
# 📲 هدایت مستقیم /pwa و /app به وباپ (/student/) — مسیر قدیمی منسوخ است
@app.get("/pwa", include_in_schema=False)
@app.get("/pwa/", include_in_schema=False)
@app.get("/app", include_in_schema=False)
@app.get("/app/", include_in_schema=False)
async def _legacy_redirect():
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/student/install", status_code=307)


if not _WA_MOUNTED:
    # رفتار قبلی حفظ شد (پاسخ تشخیصی به‌جای 404 بی‌نام‌ونشان)، فقط
    # با status دقیق‌تر و راهنمای build.
    @app.get("/admin", include_in_schema=False)
    @app.get("/admin/", include_in_schema=False)
    async def _wa_not_built():
        return JSONResponse(
            status_code=503,
            content={
                "detail": "web-admin build not present (webadmin/dist)",
                "hint": "build it: cd webadmin && npm ci && npm run build",
            },
        )



# ──────────────────────────────────────────────────────────
#  ریشهٔ دامنه → لندینگ
#  بیلد لندینگ نباشد، ۳۰۷ به /student/welcome برمیگردد — یعنی هیچ
#  deployی با نبودِ بیلد نمیشکند.
# ──────────────────────────────────────────────────────────
@app.get("/", include_in_schema=False)
async def _root():
    from fastapi.responses import FileResponse, RedirectResponse
    if os.path.isfile(_LANDING_INDEX):
        return FileResponse(_LANDING_INDEX, media_type="text/html")
    return RedirectResponse(url="/student/welcome", status_code=307)


@app.get("/favicon.ico", include_in_schema=False)
async def _favicon_ico():
    from fastapi.responses import FileResponse, Response
    fav = os.path.join(_PUBLIC_DIR, "icons", "favicon-64.png")
    if os.path.isfile(fav):
        return FileResponse(fav, media_type="image/png")
    return Response(status_code=204)


@app.get("/favicon-64.png", include_in_schema=False)
async def _favicon_64():
    from fastapi.responses import FileResponse, Response
    fav = os.path.join(_PUBLIC_DIR, "icons", "favicon-64.png")
    if os.path.isfile(fav):
        return FileResponse(fav, media_type="image/png")
    return Response(status_code=204)


@app.get("/manifest.webmanifest", include_in_schema=False)
async def _manifest():
    from fastapi.responses import FileResponse, Response
    mf = os.path.join(_PUBLIC_DIR, "manifest.webmanifest")
    if os.path.isfile(mf):
        return FileResponse(mf, media_type="application/manifest+json")
    return Response(status_code=204)


@app.get("/sw.js", include_in_schema=False)
async def _sw():
    from fastapi.responses import FileResponse, Response
    sw_file = os.path.join(_ROOT, "apps", "student", "dist", "sw.js")
    if os.path.isfile(sw_file):
        return FileResponse(sw_file, media_type="application/javascript")
    return Response(status_code=204)


# ──────────────────────────────────────────────────────────
#  🗂️ سربرگهای کشِ فایلهای استاتیک فرانتاند
#    /admin/assets/<hash> و /student/assets/<hash> → immutable، یکساله
#    /landing-assets/<hash> → immutable، یکساله
#    بقیه → must-revalidate (تا deploy تازه سریع دیده شود)
# ──────────────────────────────────────────────────────────
@app.middleware("http")
async def _spa_cache_headers(request, call_next):
    resp = await call_next(request)
    try:
        path = _raw_path(request)   # 🛡 AUDIT-R4 — مسیر خام (ضدِ Host-header confusion)
    except Exception:
        path = ""
    # ⚡ PERF (2026-11-29): فونت/آیکون/برند نام hashشده ندارند ولی عملاً تغییر
    # نمیکنند؛ بدون Cache-Control هر بار بارگذاری صفحه دوباره درخواست میشدند
    # (مانیتورینگ: /fonts/* و /icons/* حدود ۹۰۰ms). manifest و brand-app-icon
    # هم نباید must-revalidate شوند. مسیرهای /app و /pwa در v5 حذف شدند.
    if (path.startswith("/admin/assets/")
            or path.startswith("/landing-assets/")
            or path.startswith("/student/assets/")
            or path.startswith(("/fonts/", "/icons/", "/brand/"))
            or path.endswith(("manifest.webmanifest", "brand-app-icon.webp", "favicon-64.png"))):
        resp.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
    elif path == "/" or path == "/index.html":
        # لندینگ: همیشه تازه چک شود تا لینکهای تازه سریع دیده شوند
        if resp.headers.get("Cache-Control") is None and resp.status_code == 200:
            resp.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
    elif path in ("/admin", "/student") or path.startswith(("/admin/", "/student/")):
        if resp.headers.get("Cache-Control") is None and resp.status_code == 200:
            resp.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
    return resp


# 🛡 W1 — global rate limit (120/min per IP on /api/*) — best-effort
@app.middleware("http")
async def _w1_rate_limit(request, call_next):
    if _rl_check_global is not None:
        # Media byte streams already have a per-user hourly limiter at the
        # router level. Counting them again against the shared 120/min IP
        # bucket made one student's lecture playback exhaust the bucket for
        # everyone behind the same NAT/CGNAT and surface false 429 errors.
        # Browsers issue many Range requests per playback, so exclude them.
        path = request.url.path or ""
        if not path.startswith(("/api/resources/preview/", "/api/references/preview/")):
            try:
                await _rl_check_global(request)
            except Exception as e:
                # rate limited → return 429 (preserves Retry-After header)
                from fastapi import HTTPException as _HE
                if isinstance(e, _HE) and getattr(e, "status_code", None) == 429:
                    from fastapi.responses import JSONResponse as _JR
                    return _JR(status_code=429, content={"detail": "rate_limited"}, headers=getattr(e, "headers", None) or {"Retry-After": "60"})
                # other errors → fail-open
                pass
    return await call_next(request)


# ──────────────────────────────────────────────────────────
#  👁️ حضور process ربات (برای /api/health/deep)
#  همان ایده‌ی /api/admin/bot-status، اما کش‌شده: سلامت‌سنجی هر
#  چند ثانیه نباید هر بار /proc را اسکن کند.
# ──────────────────────────────────────────────────────────
_BOT_PROC_CACHE = {"at": 0.0, "ok": False, "pid": None}
_BOT_PROC_TTL = float(os.getenv("BOT_PROC_CACHE_TTL", "10"))


def _bot_process_ok() -> tuple[bool, int | None]:
    now = time.monotonic()
    if now - _BOT_PROC_CACHE["at"] < _BOT_PROC_TTL:
        return _BOT_PROC_CACHE["ok"], _BOT_PROC_CACHE["pid"]
    ok, pid = False, None
    try:
        import psutil

        me = os.getpid()
        for p in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                args = p.info.get("cmdline") or []
                name = (p.info.get("name") or "").lower()
                exe = os.path.basename(args[0]).lower() if args else ""
                if p.info.get("pid") == me:
                    continue
                if ("python" in name or exe.startswith("python")) and any(
                    os.path.basename(str(a)) == "bot.py" for a in args[1:]
                ):
                    ok, pid = True, p.info.get("pid")
                    break
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except Exception:
        ok, pid = False, None
    _BOT_PROC_CACHE.update({"at": now, "ok": ok, "pid": pid})
    return ok, pid

# ══════════════════════════════════════════════════════════
#  🌐 /student — بازنشستهٔ دائم (410)
#
#  موج v3: نسخهٔ «کروم» (apps/student) از مخزن حذف شد و تنها
#  رابط دانشجو، مینی‌اپ آبی روی /app است. این فراخوانی فقط
#  پاسخ 410 + راهنما می‌دهد تا لینک‌های قدیمی به صفحهٔ سفید /
#  404 گمراه‌کننده نرسند. احراز هویت `/api/web/*` دست‌نخورده است.
#
#  این فراخوانی باید **آخرین دستور فایل** بماند: ترتیب ثبت،
#  اولویت تطبیق مسیرها را تعیین می‌کند.
# ══════════════════════════════════════════════════════════
web_student.mount(app)
