"""Hoshyar AI endpoints for the Telegram Mini App.

The router deliberately keeps provider credentials and remote file URIs on the
backend. The Mini App only receives safe metadata for an active reference
file. Media is read with a hard byte limit and validated from its signature,
not merely from the client supplied Content-Type header.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from datetime import datetime, timedelta
from pathlib import PurePath

import httpx
from fastapi import (
    APIRouter, Depends, File, Form, HTTPException, Query,
    Request, UploadFile, WebSocket, WebSocketDisconnect,
)
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.services.ai_solver import (
    MAX_INPUT_CHARS,
    MAX_MEDIA_BYTES,
    AIError,
    AiImageError,
    IMAGE_ASPECT_RATIOS,
    IMAGE_PROMPT_MAX,
    ask_ai_stream,

    IMAGE_PROMPT_MIN,
    LIVE_MODEL_CATALOG,
    DEFAULT_LIVE_MODEL,
    DEFAULT_LIVE_TEMPERATURE,
    DEFAULT_VOICE_PROMPT,
    LIVE_THINKING_LEVELS,
    LIVE_TRANSLATE_LANGUAGES,
    PREBUILT_TTS_VOICES,
    build_live_language_lock_turn,
    build_live_setup_message,
    connect_gemini_live_with_failover,
    execute_live_tool_calls,
    is_non_persian_output_drift,
    parse_live_server_message,
    repair_foreign_stt_to_persian,
    run_with_key_failover,
    sanitize_live_persian_transcript,
    ai_claim_inflight,
    ai_is_inflight,
    ai_release_inflight,
    _clear_memory,
    _gemini_upload_file,
    _get_history,
    _remember,
    _transcode_ogg_opus_to_wav,
    ask_ai,
    check_and_consume_quota,
    generate_image,
    get_ai_config,
    record_token_usage,
)
from backend.api.auth import (
    ADMIN_ID, WA_SESSION_COOKIE, get_current_user,
    require_feature, resolve_web_session, verify_telegram_init_data,
)
from backend.api.rate_limit import rate_limit_dependency, rate_limit_user
from backend.database.database import db
from backend.services import image_jobs
from backend.services.ai_solver import (
    enhance_image_prompt,
    flow_provider_health, web2api_provider_info,
)
from backend.core.time_utils import now_utc, parse_machine_datetime, today_tehran, utc_now_iso

logger = logging.getLogger(__name__)
router = APIRouter()

REFERENCE_TTL_HOURS = 48
_READ_CHUNK_BYTES = 1024 * 1024

_SUPPORTED_AUDIO_MIMES = {
    "audio/aac",
    "audio/flac",
    "audio/m4a",
    "audio/mp3",
    "audio/mp4",
    "audio/mpeg",
    "audio/ogg",
    "audio/wav",
    "audio/webm",
    "audio/x-aac",
    "audio/x-m4a",
    "audio/x-wav",
}


class AskRequest(BaseModel):
    message: str = Field(
        min_length=1,
        max_length=MAX_INPUT_CHARS,
    )
    # گفت‌وگوی چندگانه — مقدار None یا 'legacy' یعنی رشته‌ی مشترک قدیمی
    # با ربات؛ مقدار آیدی، یعنی گفت‌وگوی مستقل مینی‌اپ (مسیر افزایشی).
    conversation_id: str | None = Field(
        default=None,
        max_length=40,
    )
    # W3 — «پاسخ دوباره»: اگر آخرین دورِ گفتوگو همین پرسش باشد، آن دور
    # (پرسش + پاسخ) برداشته و دوباره پرسیده میشود. پیشفرض False ⇒
    # کلاینتهای قدیمی (ربات/مینیاپ) دقیقاً رفتار قبلی را میبینند.
    regenerate: bool = False
    # W3 — رویداد «event: start» (شناسهی گفتوگو، عنوان خودکار) فقط وقتی
    # کلاینت بخواهد فرستاده میشود؛ بدون آن، فرمت سیمِ SSE دقیقاً همان
    # قبلی است (token… سپس done) تا کلاینتهای قدیمی نشکنند.
    stream_meta: bool = False


class ConversationCreate(BaseModel):
    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=80,
    )


class ConversationPatch(BaseModel):
    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=80,
    )
    pinned: bool | None = None
    archived: bool | None = None


class ReportRequest(BaseModel):
    question: str = Field(
        min_length=1,
        max_length=MAX_INPUT_CHARS,
    )
    answer: str = Field(
        min_length=1,
        max_length=12000,
    )


def _safe_int(value, default: int = 0) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError, OverflowError):
        return default


def _public_history(items: list) -> list[dict]:
    result = []

    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue

        role = item.get("role")
        if role not in ("user", "assistant", "model"):
            continue

        result.append(
            {
                "role": "assistant" if role == "model" else role,
                "text": str(item.get("text") or "")[:12000],
            }
        )

    return result


def _parse_datetime(value) -> datetime | None:
    try:
        return parse_machine_datetime(value)
    except (TypeError, ValueError):
        return None


def _now_for(_value: datetime) -> datetime:
    return now_utc()


def _public_reference(document: dict | None) -> dict | None:
    """Return metadata without exposing Gemini private file URI."""

    if not isinstance(document, dict):
        return None

    if not document.get("uri"):
        return None

    uploaded_at = _parse_datetime(document.get("at"))

    expires_at = (
        uploaded_at + timedelta(hours=REFERENCE_TTL_HOURS)
        if uploaded_at
        else None
    )

    expired = bool(
        expires_at
        and _now_for(expires_at) >= expires_at
    )

    return {
        "name": str(
            document.get("name") or "سند مرجع"
        )[:100],
        "mime": str(
            document.get("mime") or "application/pdf"
        )[:100],
        "uploaded_at": (
            uploaded_at.isoformat()
            if uploaded_at
            else None
        ),
        "expires_at": (
            expires_at.isoformat()
            if expires_at
            else None
        ),
        "expired": expired,
    }


async def _active_reference(user_id: int) -> dict | None:
    document = await db.ai_get_doc(user_id)
    public = _public_reference(document)

    if public and public["expired"]:
        await db.ai_clear_doc(user_id)
        return None

    return public


def _clean_filename(
    filename: str | None,
    fallback: str,
) -> str:
    raw = PurePath(
        str(filename or fallback).replace("\\", "/")
    ).name

    cleaned = re.sub(
        r"[\x00-\x1f\x7f]",
        "",
        raw,
    ).strip(" .")

    return (cleaned or fallback)[:100]


def _normalise_content_type(value: str | None) -> str:
    return (
        str(value or "")
        .split(";", 1)[0]
        .strip()
        .lower()
    )


def _detect_media(
    data: bytes,
    declared_type: str | None,
    filename: str | None,
) -> tuple[str, str]:
    """Detect supported media using magic bytes."""

    head = data[:64]
    declared = _normalise_content_type(declared_type)
    suffix = PurePath(filename or "").suffix.lower()

    if head.startswith(b"%PDF-"):
        return "pdf", "application/pdf"

    if head.startswith(b"\xff\xd8\xff"):
        return "image", "image/jpeg"

    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "image/png"

    if (
        len(head) >= 12
        and head[:4] == b"RIFF"
        and head[8:12] == b"WEBP"
    ):
        return "image", "image/webp"

    if (
        len(head) >= 12
        and head[:4] == b"RIFF"
        and head[8:12] == b"WAVE"
    ):
        return "audio", "audio/wav"

    if head.startswith(b"OggS"):
        return "audio", "audio/ogg"

    if head.startswith(b"fLaC"):
        return "audio", "audio/flac"

    if head.startswith(b"\x1aE\xdf\xa3"):
        return "audio", "audio/webm"

    if head.startswith(b"ID3") or (
        len(head) >= 2
        and head[0] == 0xFF
        and (head[1] & 0xE0) == 0xE0
    ):
        if (
            declared in {"audio/aac", "audio/x-aac"}
            or suffix == ".aac"
        ):
            return "audio", "audio/aac"

        return "audio", "audio/mpeg"

    if len(head) >= 12 and head[4:8] == b"ftyp":
        if declared.startswith("video/"):
            raise HTTPException(
                status_code=415,
                detail=(
                    "فایل ویدیویی پشتیبانی نمی‌شود؛ "
                    "فقط فایل صوتی بفرستید"
                ),
            )

        return "audio", "audio/mp4"

    if head.startswith(b"ADIF"):
        return "audio", "audio/aac"

    audio_extensions = {
        ".aac",
        ".flac",
        ".m4a",
        ".mp3",
        ".mp4",
        ".oga",
        ".ogg",
        ".wav",
        ".webm",
    }

    if (
        declared in _SUPPORTED_AUDIO_MIMES
        and suffix in audio_extensions
    ):
        canonical = {
            "audio/mp3": "audio/mpeg",
            "audio/m4a": "audio/mp4",
            "audio/x-m4a": "audio/mp4",
            "audio/x-wav": "audio/wav",
            "audio/x-aac": "audio/aac",
        }.get(
            declared,
            declared,
        )

        return "audio", canonical

    raise HTTPException(
        status_code=415,
        detail=(
            "فرمت فایل پشتیبانی نمی‌شود؛ "
            "عکس JPG/PNG/WEBP، فایل PDF "
            "یا فایل صوتی بفرستید"
        ),
    )


async def _read_upload_limited(upload: UploadFile) -> bytes:
    declared_size = getattr(
        upload,
        "size",
        None,
    )

    if declared_size and declared_size > MAX_MEDIA_BYTES:
        raise HTTPException(
            status_code=413,
            detail=(
                "حجم فایل نباید بیشتر از "
                f"{MAX_MEDIA_BYTES // (1024 * 1024)} "
                "مگابایت باشد"
            ),
        )

    chunks: list[bytes] = []
    total = 0

    while True:
        chunk = await upload.read(_READ_CHUNK_BYTES)

        if not chunk:
            break

        total += len(chunk)

        if total > MAX_MEDIA_BYTES:
            raise HTTPException(
                status_code=413,
                detail=(
                    "حجم فایل نباید بیشتر از "
                    f"{MAX_MEDIA_BYTES // (1024 * 1024)} "
                    "مگابایت باشد"
                ),
            )

        chunks.append(chunk)

    if not chunks:
        raise HTTPException(
            status_code=400,
            detail="فایل خالی است",
        )

    return b"".join(chunks)


def _validate_message(
    message: str | None,
    *,
    required: bool,
) -> str:
    text = str(message or "").strip()

    if required and not text:
        raise HTTPException(
            status_code=422,
            detail="متن سؤال را وارد کنید",
        )

    if len(text) > MAX_INPUT_CHARS:
        raise HTTPException(
            status_code=422,
            detail=(
                "متن سؤال نباید بیشتر از "
                f"{MAX_INPUT_CHARS} کاراکتر باشد"
            ),
        )

    return text


async def _acquire_user(user_id: int) -> None:
    """ادعای «یک پرسشِ در جریان» — مشترک با پراسسِ ربات.

    🔧 FIX: قبلاً فقط `_busy_users` (setِ همین پراسس) چک می‌شد، پس یک
    کاربر می‌توانست هم‌زمان از ربات و از مینی‌اپ بپرسد و هر دو رد شوند.
    حالا همان قفلِ دیتابیسیِ `ai_inflight` گرفته می‌شود که ربات هم
    می‌گیرد ⇒ «یکی در لحظه» واقعاً سراسری است. رفتار روی خطا (۴۰۹ با
    همان متن) دست‌نخورده مانده تا فرانت‌اند تغییری لازم نداشته باشد.
    """
    if not await ai_claim_inflight(user_id):
        raise HTTPException(
            status_code=409,
            detail=(
                "پاسخ قبلی هنوز "
                "در حال آماده‌شدن است"
            ),
        )


async def _ensure_available(user_id: int) -> dict:
    if await db.ai_is_banned(user_id):
        raise HTTPException(
            status_code=403,
            detail=(
                "دسترسی شما به هوشیار "
                "مسدود شده است"
            ),
        )

    config = await get_ai_config()

    if not config.get("enabled"):
        raise HTTPException(
            status_code=503,
            detail=(
                config.get("disabled_message")
                or (
                    "هوشیار فعلاً توسط "
                    "مدیریت غیرفعال است"
                )
            ),
        )

    if not config.get("api_key"):
        raise HTTPException(
            status_code=503,
            detail=(
                "هوشیار هنوز توسط "
                "مدیریت آماده نشده است"
            ),
        )

    return config


async def _consume_quota(user_id: int) -> tuple[int, int]:
    allowed, used, limit = await check_and_consume_quota(
        user_id
    )

    used = max(
        0,
        _safe_int(used),
    )
    limit = max(
        0,
        _safe_int(limit),
    )

    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=(
                "سهمیه روزانه هوشیار "
                f"تمام شده است ({used}/{limit})"
            ),
        )

    return used, limit


def _usage_payload(
    used: int,
    limit: int,
) -> dict:
    return {
        "used_today": used,
        "daily_limit": limit,
        "remaining": (
            max(0, limit - used)
            if limit
            else None
        ),
        "unlimited": limit == 0,
    }


async def _ask_provider(
    *,
    user_id: int,
    prompt: str,
    history_items: list,
    memory_label: str,
    used: int,
    limit: int,
    media_bytes: bytes | None = None,
    media_mime: str = "image/jpeg",
    conv: tuple | None = None,
) -> dict:
    answer, tokens = await ask_ai(
        text=prompt or None,
        image_bytes=media_bytes,
        image_mime=media_mime,
        history=history_items,
        uid=user_id,
    )

    answer = str(answer or "").strip()

    if not answer:
        raise HTTPException(
            status_code=502,
            detail="هوشیار پاسخی برنگرداند",
        )

    token_count = max(
        0,
        _safe_int(tokens),
    )

    if conv is not None:
        # مسیر گفت‌وگوی مستقل مینی‌اپ — به‌جای حافظه‌ی مشترک ai_mem،
        # دورِ پرسش/پاسخ در سندِ خودِ گفت‌وگو ذخیره می‌شود (اتمیک).
        conv_id, conv_doc = conv
        now_iso = utc_now_iso()

        title = None
        if not _safe_int(conv_doc.get("msg_count")):
            # اولین دور — عنوان خودکار از خودِ پیام کاربر
            raw_title = re.sub(
                r"^\[[^\]]*\]\s*", "", memory_label or ""
            ).strip().split("\n")[0][:38]
            title = raw_title or "گفت‌وگوی رسانه‌ای"

        ok = await db.ai_conv_append(
            conv_id,
            user_id,
            {
                "r": "user",
                "t": (memory_label or "")[:12000],
                "at": now_iso,
            },
            {
                "r": "assistant",
                "t": answer[:12000],
                "at": now_iso,
            },
            title,
            preview=answer,
            max_items=CONV_MAX_ITEMS,
        )

        if not ok:
            logger.warning(
                "append به گفت‌وگوی %s ناموفق بود", conv_id
            )
    else:
        # مسیر legacy — دقیقاً همان رفتار قبلی: حافظه‌ی مشترک با ربات
        await _remember(
            user_id,
            "user",
            memory_label,
        )

        await _remember(
            user_id,
            "assistant",
            answer,
        )

    await record_token_usage(
        user_id,
        token_count,
    )

    result = {
        "answer": answer,
        "tokens": token_count,
        **_usage_payload(
            used,
            limit,
        ),
    }

    if conv is not None:
        result["conversation_id"] = conv_id

    return result


def _gemini_file_name(
    file_info: dict | None,
) -> str | None:
    if (
        isinstance(file_info, dict)
        and file_info.get("name")
    ):
        name = str(
            file_info["name"]
        ).strip().lstrip("/")

        if name.startswith("files/"):
            return name

        return None

    uri = str(
        (file_info or {}).get("uri")
        or ""
    )

    match = re.search(
        r"/(files/[^/?#]+)",
        uri,
    )

    return (
        match.group(1)
        if match
        else None
    )


async def _wait_for_gemini_file(
    api_key: str,
    file_info: dict,
) -> dict:
    """Wait for Gemini PDF processing."""

    state = str(
        file_info.get("state") or ""
    ).upper()

    if state == "ACTIVE" or not state:
        return file_info

    if state == "FAILED":
        raise AIError(
            "پردازش PDF توسط سرویس "
            "هوش مصنوعی ناموفق بود"
        )

    remote_name = _gemini_file_name(
        file_info
    )

    if not remote_name:
        return file_info

    url = (
        "https://generativelanguage."
        "googleapis.com/v1beta/"
        f"{remote_name}"
    )

    headers = {
        "x-goog-api-key": api_key,
    }

    try:
        async with httpx.AsyncClient(
            timeout=20
        ) as client:
            for _ in range(15):
                await asyncio.sleep(1.5)

                response = await client.get(
                    url,
                    headers=headers,
                )

                if response.status_code != 200:
                    continue

                current = response.json() or {}

                current_state = str(
                    current.get("state")
                    or ""
                ).upper()

                if current_state == "ACTIVE":
                    return current

                if current_state == "FAILED":
                    raise AIError(
                        "پردازش PDF توسط سرویس "
                        "هوش مصنوعی ناموفق بود"
                    )

    except AIError:
        raise

    except (
        httpx.HTTPError,
        ValueError,
    ):
        logger.warning(
            "Checking Gemini reference "
            "state failed",
            exc_info=True,
        )

    raise AIError(
        "آماده‌سازی PDF بیش از حد "
        "طول کشید؛ کمی بعد دوباره "
        "امتحان کنید"
    )


async def _delete_remote_reference(
    config: dict,
    document: dict | None,
) -> None:
    """Best-effort privacy cleanup."""

    if (
        config.get("provider") != "gemini"
        or not config.get("api_key")
    ):
        return

    remote_name = _gemini_file_name(
        document
    )

    if not remote_name:
        return

    try:
        async with httpx.AsyncClient(
            timeout=15
        ) as client:
            await client.delete(
                (
                    "https://generativelanguage."
                    "googleapis.com/v1beta/"
                    f"{remote_name}"
                ),
                headers={
                    "x-goog-api-key": (
                        config["api_key"]
                    )
                },
            )

    except httpx.HTTPError:
        logger.info(
            "Remote Gemini reference "
            "cleanup failed",
            exc_info=True,
        )


async def _store_pdf_reference(
    *,
    user_id: int,
    config: dict,
    data: bytes,
    filename: str,
) -> dict:
    previous = await db.ai_get_doc(
        user_id
    )

    # ⭐ م7 — آپلود + فعال‌سازی با فال‌بکِ کلید بعدی (سهمیه/خطای کلید)
    async def _upload_pdf_once(api_key: str) -> dict:
        fi = await _gemini_upload_file(
            api_key,
            data,
            "application/pdf",
            filename,
        )
        return await _wait_for_gemini_file(
            api_key,
            fi,
        )

    uploaded = await run_with_key_failover(
        config.get("provider") or "gemini",
        config.get("api_key_list") or [config.get("api_key") or ""],
        _upload_pdf_once,
        label="pdf-upload",
    )

    uri = uploaded.get("uri")

    if not uri:
        raise AIError(
            "سرویس هوش مصنوعی "
            "شناسه فایل را برنگرداند"
        )

    mime = (
        uploaded.get("mimeType")
        or "application/pdf"
    )

    await db.ai_set_doc(
        user_id,
        uri,
        mime,
        filename,
    )

    if (
        previous
        and previous.get("uri") != uri
    ):
        await _delete_remote_reference(
            config,
            previous,
        )

    return await _active_reference(
        user_id
    )


@router.get("/status")
async def status(
    user=Depends(get_current_user),
):
    config = await get_ai_config()
    database_user = user.get("_db") or {}

    banned = await db.ai_is_banned(
        user["id"]
    )

    # 🌊 W6/MISS-04 — نمایش سقف پلنی (نه سراسری)
    limit = max(
        0,
        _safe_int(
            await db.ai_limit_for_user(
                user["id"], config.get("daily_limit")
            )
        ),
    )

    today = today_tehran().isoformat()

    used = (
        max(
            0,
            _safe_int(
                database_user.get(
                    "ai_usage_count"
                )
            ),
        )
        if database_user.get("ai_usage_date") == today
        else 0
    )

    provider = str(
        config.get("provider") or ""
    )

    return {
        "enabled": bool(
            config.get("enabled")
        ),
        "banned": bool(banned),
        "provider": provider,
        "model": str(
            config.get("model") or ""
        ),
        "daily_limit": limit,
        "used_today": used,
        "remaining": (
            max(0, limit - used)
            if limit
            else None
        ),
        "unlimited": limit == 0,
        "disabled_message": str(
            config.get(
                "disabled_message"
            )
            or ""
        ),
        "max_input_chars": MAX_INPUT_CHARS,
        "max_media_bytes": MAX_MEDIA_BYTES,
        "capabilities": {
            "text": True,
            "image": provider in {
                "gemini",
                "openrouter",
                "flow",
                "web2api",
            },
            "pdf": provider == "gemini",
            "audio": provider == "gemini",
            "reference_document": (
                provider == "gemini"
            ),
        },
        "active_reference": (
            await _active_reference(
                user["id"]
            )
        ),
    }


@router.get("/history")
async def history(
    user=Depends(require_feature("ai_chat")),
):
    items = await _get_history(
        user["id"]
    )

    return {
        "messages": _public_history(
            items
        )
    }


# ══════════════════════════════════════════════════
#  گفت‌وگوهای چندگانه‌ی مینی‌اپ — افزایشی:
#  مسیر legacy (حافظه‌ی مشترک ai_mem با ربات) بالا
#  عیناً حفظ است؛ این بخش فقط رشته‌های مستقلِ
#  مدیریت‌شده (پین/آرشیو/حذف/تغییر نام) را اضافه
#  می‌کند. رشته‌ی legacy در لیست با id ثابت 'legacy'
#  دیده می‌شود تا هیچ چیزی پنهان نشود.
# ══════════════════════════════════════════════════

CONV_MAX_ITEMS = 120       # سقف پیام‌های ذخیره‌شده در هر گفت‌وگو
CONV_CONTEXT_ITEMS = 10    # ۵ دورِ آخر → کانتکست مدل
DEFAULT_CONV_TITLE = "گفت‌وگوی جدید"  # همان املای ai_conv_create (با نیمفاصله)
# عنوانهایی که «هنوز نامگذاری نشده» حساب میشوند — هر دو املا، چون دادهی قدیمی
# ممکن است بدون نیمفاصله ذخیره شده باشد.
_UNTITLED = {"", DEFAULT_CONV_TITLE, DEFAULT_CONV_TITLE.replace("‌", "")}
CONV_PAGE_MAX = 200        # سقفِ فعلیِ ai_conv_list — صفحهبندی روی همین برش


def _auto_title(message: str) -> str:
    """W3 — عنوانِ خودکار از اولین پرسش: پیشوندِ [برچسب] حذف، اولین خط،
    فاصلههای تکراری جمع، حداکثر ۴۰ نویسه و برش روی مرزِ واژه."""
    text = re.sub(r"^\[[^\]]*\]\s*", "", str(message or "")).strip()
    text = re.sub(r"\s+", " ", text.split("\n")[0]).strip()
    if len(text) > 40:
        cut = text[:40]
        space = cut.rfind(" ")
        text = (cut[:space] if space >= 24 else cut).rstrip(" ،,.:؛") + "…"
    return text or DEFAULT_CONV_TITLE


def _conv_public(doc: dict) -> dict:
    return {
        "id": str(doc.get("_id")),
        "title": str(doc.get("title") or "گفت‌وگوی جدید"),
        "pinned": bool(doc.get("pinned")),
        "archived": bool(doc.get("archived")),
        "preview": str(doc.get("preview") or "")[:90],
        "count": _safe_int(doc.get("msg_count")),
        "legacy": False,
        "created_at": doc.get("created_at"),
        "updated_at": doc.get("updated_at"),
    }


def _conv_context_items(doc: dict) -> list:
    """۵ دورِ آخر گفت‌وگو به شکل مورد انتظار ask_ai —
    متن هر آیتم برای کنترل توکن مثل حافظه‌ی مشترک پیرایش می‌شود."""
    items = doc.get("items") or []
    return [
        {
            "role": it.get("r"),
            "text": str(it.get("t") or "")[:1200],
        }
        for it in items[-CONV_CONTEXT_ITEMS:]
        if it.get("r") in ("user", "assistant", "model")
    ]


def _conv_messages_public(doc: dict) -> list:
    messages = []
    for it in doc.get("items") or []:
        if it.get("r") not in ("user", "assistant", "model"):
            continue
        messages.append({
            "role": "assistant" if it.get("r") == "model" else it.get("r"),
            "text": str(it.get("t") or "")[:12000],
            "at": it.get("at"),
        })
    return messages


async def _load_conv(cid: str, user_id: int) -> dict:
    doc = await db.ai_conv_get(cid, user_id)
    if not doc:
        raise HTTPException(
            status_code=404,
            detail="گفت‌وگو پیدا نشد",
        )
    return doc


def _conv_matches(item: dict, needle: str) -> bool:
    hay = f"{item.get('title') or ''} {item.get('preview') or ''}".casefold()
    return needle in hay


@router.get("/conversations")
async def list_conversations(
    user=Depends(require_feature("ai_chat")),
    include_archived: bool = False,
    q: str | None = Query(default=None, max_length=80),
    limit: int | None = Query(default=None, ge=1, le=CONV_PAGE_MAX),
    offset: int = Query(default=0, ge=0, le=10_000),
):
    """فهرست گفتوگوها. بدون q/limit/offset پاسخ دقیقاً همان قبلی است
    (افزوده شدن total/has_more سازگار رو به عقب است)."""
    user_id = user["id"]
    docs = await db.ai_conv_list(
        user_id,
        include_archived=include_archived,
    )
    items = [_conv_public(d) for d in docs]
    needle = (q or "").strip().casefold()

    # رشته‌ی مشترک با ربات تلگرام — همان حافظه‌ی ai_mem که امروز هم
    # بین دو کانال مشترک است؛ بعد از گفت‌وگوهای پین‌شده می‌نشیند.
    mem, mem_at = await db.ai_get_memory(user_id)
    if mem:
        last = mem[-1]
        legacy = {
            "id": "legacy",
            "title": "گفت‌وگوی مشترک با ربات",
            "pinned": False,
            "archived": False,
            "preview": str(last.get("t") or "")[:90],
            "count": len(mem),
            "legacy": True,
            "created_at": None,
            "updated_at": (
                mem_at.isoformat()
                if isinstance(mem_at, datetime)
                else None
            ),
        }
        pinned_count = sum(
            1 for i in items if i["pinned"]
        )
        items.insert(pinned_count, legacy)

    if needle:
        items = [i for i in items if _conv_matches(i, needle)]

    total = len(items)
    # شناسهٔ گفتگوی اصلی (منبع واحد ربات + وب) — کلاینت از آن بهعنوان
    # پیشفرض استفاده میکند تا سوییچbetween ربات و وب ادامه یابد.
    main_id = await db.ai_conv_get_or_create_main(user_id)
    if limit is None and not offset:
        # مسیر قدیمی — همان شکل پاسخ، فقط total + main_conversation_id اضافه شد
        return {"conversations": items, "total": total, "has_more": False,
                "main_conversation_id": main_id}

    end = offset + (limit or CONV_PAGE_MAX)
    return {
        "conversations": items[offset:end],
        "total": total,
        "has_more": end < total,
        "main_conversation_id": main_id,
    }


@router.post("/conversations")
async def create_conversation(
    body: ConversationCreate,
    user=Depends(require_feature("ai_chat")),
):
    user_id = user["id"]
    # تمیزکاری: گفت‌وگوهای خالیِ رهاشده‌ی قبلی نمانند
    await db.ai_conv_delete_empty(user_id)
    cid = await db.ai_conv_create(
        user_id,
        title=(body.title or "گفت‌وگوی جدید"),
    )
    return {"id": cid}


def _page_messages(messages: list, before: int | None, limit: int | None) -> dict:
    """W3 — هر پیام index پایدار (جایگاه در رشته) میگیرد؛ before/limit
    اختیاریاند و بدون آنها کل فهرست مثل قبل برمیگردد."""
    for i, m in enumerate(messages):
        m["index"] = i
    total = len(messages)
    if before is None and limit is None:
        return {"messages": messages, "total": total, "has_more": False}
    end = min(total, before) if before is not None else total
    start = max(0, end - limit) if limit is not None else 0
    return {"messages": messages[start:end], "total": total, "has_more": start > 0}


@router.get("/conversations/{cid}/messages")
async def conversation_messages(
    cid: str,
    user=Depends(require_feature("ai_chat")),
    before: int | None = Query(default=None, ge=0),
    limit: int | None = Query(default=None, ge=1, le=200),
):
    if cid == "legacy":
        # نام مستعار («legacy») برای گفتگوی اصلیمشترک ربات + وب.
        #首批 از منبع واحد (ai_conversations) میخوانیم؛ اگر خالی بود
        # (مثلاً در تستهای قدیمی یا قبل از مهاجرت) از ai_mem قدیمی
        # میخوانیم تا لینکها و test_w3_ai_conversations نشکنند.
        main_items = await db.ai_conv_get_main_items(user["id"], max_items=200)
        if not main_items:
            raw, _ = await db.ai_get_memory(user["id"])
            main_items = list(raw or [])
        return _page_messages(
            [
                {
                    "role": (
                        "assistant"
                        if it.get("r") == "model"
                        else it.get("r")
                    ),
                    "text": str(it.get("t") or "")[:12000],
                    "at": it.get("at"),
                }
                for it in main_items
                if it.get("r") in ("user", "assistant", "model")
            ],
            before,
            limit,
        )

    doc = await _load_conv(cid, user["id"])
    return _page_messages(_conv_messages_public(doc), before, limit)


@router.patch("/conversations/{cid}")
async def update_conversation(
    cid: str,
    body: ConversationPatch,
    user=Depends(require_feature("ai_chat")),
):
    if cid == "legacy":
        raise HTTPException(
            status_code=400,
            detail="رشته‌ی مشترک با ربات قابل ویرایش نیست",
        )

    patch = body.model_dump(exclude_unset=True)
    ok = await db.ai_conv_update(
        cid, user["id"], patch
    )
    if not ok:
        raise HTTPException(
            status_code=404,
            detail="گفت‌وگو پیدا نشد یا تغییری نکرد",
        )
    return {"ok": True}


@router.delete("/conversations/{cid}")
async def delete_conversation(
    cid: str,
    user=Depends(require_feature("ai_chat")),
):
    user_id = user["id"]

    if cid == "legacy":
        # پاک‌کردن رشته‌ی مشترک = همان DELETE /history + سند مرجع
        await _clear_memory(user_id)
        document = await db.ai_get_doc(user_id)
        if document:
            await db.ai_clear_doc(user_id)
            try:
                await _delete_remote_reference(
                    await get_ai_config(),
                    document,
                )
            except Exception:
                logger.info("legacy reference cleanup failed", exc_info=True)
        return {"ok": True, "legacy": True}

    ok = await db.ai_conv_delete(cid, user_id)
    if not ok:
        raise HTTPException(
            status_code=404,
            detail="گفت‌وگو پیدا نشد",
        )
    return {"ok": True}


@router.post("/conversations/{cid}/duplicate")
async def duplicate_conversation(
    cid: str,
    user=Depends(require_feature("ai_chat")),
):
    """رونوشت کامل گفت‌وگو در یک رشته‌ی جدید.
    legacy هم پشتیبانی می‌شود: حافظه‌ی مشترک با ربات به یک رشته‌ی
    مستقل تبدیل می‌شود (بدون دست‌خوردن به خودِ حافظه‌ی مشترک)."""
    user_id = user["id"]
    now_iso = utc_now_iso()

    if cid == "legacy":
        raw, _ = await db.ai_get_memory(user_id)
        items = [
            {
                "r": (
                    "assistant"
                    if it.get("r") == "model"
                    else it.get("r")
                ),
                "t": str(it.get("t") or "")[:12000],
                "at": now_iso,
            }
            for it in raw
            if it.get("r") in ("user", "assistant", "model")
        ]
        title = "رونوشت گفت‌وگوی مشترک"

    else:
        doc = await _load_conv(cid, user_id)
        items = [
            {
                "r": it.get("r"),
                "t": str(it.get("t") or "")[:12000],
                "at": now_iso,
            }
            for it in doc.get("items") or []
            if it.get("r") in ("user", "assistant", "model")
        ]
        title = (
            "رونوشت: "
            + str(doc.get("title") or "گفت‌وگو")
        )[:80]

    new_id = await db.ai_conv_insert_copy(
        user_id,
        title,
        items,
        max_items=CONV_MAX_ITEMS,
    )

    try:
        _u = await db.get_user(user_id) or {}
        _name = _u.get("name", str(user_id))
        try:
            _role = await db.get_actor_role_label(user_id)
        except Exception:
            _role = "student"
        await db.log_action(
            user_id, _name, _role,
            "ai_duplicate_conversation", "AI", "ai", "LOW",
            target_id=str(user_id), target_type="ai_conversation", target_label=f"conv:{cid}"[:80],
            metadata={"source": str(cid)},
            tags=["هوشیار", "رونوشت"],
        )
    except Exception:
        pass

    return {"id": new_id}


@router.post("/ask/stream", dependencies=[Depends(rate_limit_dependency("ai_ask", 30, 60, by_user=True))])
@router.post("/ask", dependencies=[Depends(rate_limit_dependency("ai_ask", 30, 60, by_user=True))])
async def ask(
    body: AskRequest,
    request: Request,
    user=Depends(require_feature("ai_chat")),
):
    user_id = user["id"]
    await rate_limit_user(user_id, "ai_ask", 30, 60)

    message = _validate_message(
        body.message,
        required=True,
    )

    await _ensure_available(user_id)
    await _acquire_user(user_id)

    accept = (request.headers.get("accept") or "").lower()
    is_sse = "text/event-stream" in accept or request.url.path.endswith("/ask/stream")

    if is_sse:
        try:
            used, limit = await _consume_quota(user_id)
            conv_id = (body.conversation_id or "").strip()
            conv_doc = (
                await _load_conv(conv_id, user_id)
                if conv_id and conv_id != "legacy"
                else None
            )
            regenerated = False
            if conv_doc and body.regenerate:
                # W3 — پاسخ دوباره: دورِ آخر (همین پرسش) برداشته میشود تا
                # کانتکست مدل و تاریخچه، پاسخ قبلی را تکرار نکنند.
                regenerated = await db.ai_conv_pop_last_turn(
                    conv_id, user_id, user_text=message
                )
                if regenerated:
                    conv_doc = await _load_conv(conv_id, user_id)
            history_items = (
                _conv_context_items(conv_doc)
                if conv_doc
                else await _get_history(user_id)
            )
        except Exception:
            rel = ai_release_inflight(user_id)
            if asyncio.iscoroutine(rel):
                await rel
            raise

        # W3 — عنوان خودکار در مسیر SSE (قبلاً فقط مسیر JSON عنوان میگذاشت)
        stream_title = (
            _auto_title(message)
            if conv_doc and not _safe_int(conv_doc.get("msg_count"))
            and str(conv_doc.get("title") or "").strip() in _UNTITLED
            else None
        )

        async def event_generator():
            accumulated_text: list[str] = []
            tokens_used = 0
            failed = False
            start_payload = {
                "conversation_id": conv_id if conv_doc else "legacy",
                "regenerated": regenerated,
            }
            if stream_title:
                start_payload["title"] = stream_title
            if body.stream_meta:
                yield f"event: start\ndata: {json.dumps(start_payload, ensure_ascii=False)}\n\n"
            try:
                try:
                    async for event in ask_ai_stream(
                        text=message, history=history_items, uid=user_id
                    ):
                        if await request.is_disconnected():
                            logger.info("Client disconnected from SSE stream user=%s", user_id)
                            break

                        if event.get("type") == "delta":
                            delta_text = event.get("text", "")
                            accumulated_text.append(delta_text)
                            payload = json.dumps({"text": delta_text}, ensure_ascii=False)
                            yield f"event: token\ndata: {payload}\n\n"
                        elif event.get("type") == "done":
                            tokens_used = event.get("tokens", 0)
                except Exception as error:
                    # W3 — خطای وسط استریم دیگر بیصدا نیست: رویداد error
                    # با پیام فارسی، و متنِ نیمهکاره (اگر بود) ذخیره میشود.
                    failed = True
                    logger.exception("Hoshyar SSE stream failed for user %s", user_id)
                    code = "provider_unavailable" if isinstance(error, AIError) else "stream_failed"
                    err_payload = json.dumps(
                        {
                            "code": code,
                            "message": (
                                str(error) if isinstance(error, AIError) and str(error)
                                else "ارتباط با سرویس هوش مصنوعی ناموفق بود"
                            ),
                            "partial": bool(accumulated_text),
                        },
                        ensure_ascii=False,
                    )
                    yield f"event: error\ndata: {err_payload}\n\n"

                full_answer = "".join(accumulated_text).strip()
                if full_answer:
                    if conv_doc:
                        await db.ai_conv_append(
                            conv_id,
                            user_id,
                            {"r": "user", "t": message[:12000], "at": utc_now_iso()},
                            {"r": "assistant", "t": full_answer[:12000], "at": utc_now_iso()},
                            title=stream_title,
                            preview=full_answer,
                            max_items=CONV_MAX_ITEMS,
                        )
                    else:
                        await _remember(user_id, "user", message)
                        await _remember(user_id, "assistant", full_answer)
                    await record_token_usage(user_id, tokens_used)
                    try:
                        await db.prestige_event(user_id, "ai_daily")
                    except Exception:
                        pass

                yield f"event: done\ndata: {json.dumps({'tokens_used': tokens_used})}\n\n"
            finally:
                rel = ai_release_inflight(user_id)
                if asyncio.iscoroutine(rel):
                    await rel

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    try:
        used, limit = await _consume_quota(
            user_id
        )

        # انشعاب چندگفت‌وگو: با conversation_id معتبر (غیر legacy)
        # کانتکست و ذخیره از سند خودِ گفت‌وگو می‌آید، نه حافظه‌ی مشترک
        conv_id = (body.conversation_id or "").strip()
        if conv_id and conv_id != "legacy":
            conv_doc = await _load_conv(conv_id, user_id)
            result = await _ask_provider(
                user_id=user_id,
                prompt=message,
                history_items=_conv_context_items(
                    conv_doc
                ),
                memory_label=message,
                used=used,
                limit=limit,
                conv=(conv_id, conv_doc),
            )
        else:
            result = await _ask_provider(
                user_id=user_id,
                prompt=message,
                history_items=(
                    await _get_history(
                        user_id
                    )
                ),
                memory_label=message,
                used=used,
                limit=limit,
            )

        # 👑 P1 — گفت‌وگوی روزانه‌ی هوشیار (idempotent per روز در DB)
        try:
            await db.prestige_event(user_id, "ai_daily")
        except Exception:
            pass

        return result

    except HTTPException:
        raise

    except AIError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error

    except Exception as error:
        logger.exception(
            "Hoshyar text request failed "
            "for user %s",
            user_id,
        )

        raise HTTPException(
            status_code=502,
            detail=(
                "ارتباط با سرویس "
                "هوش مصنوعی ناموفق بود"
            ),
        ) from error

    finally:
        rel = ai_release_inflight(user_id)
        if asyncio.iscoroutine(rel):
            await rel


@router.post("/vision", dependencies=[Depends(rate_limit_dependency("ai_vision", 20, 60, by_user=True))])
async def vision_diagnosis(
    file: UploadFile = File(...),
    prompt: str = Form(default="لطفاً این تصویر پزشکی را تحلیل و نکات آموزشی آن را توضیح دهید."),
    user=Depends(require_feature("ai_chat")),
):
    """Multi-modal medical image diagnosis and diagram explanation (TC-VIS-01, TC-VIS-02)."""
    user_id = user["id"]
    await rate_limit_user(user_id, "ai_vision", 20, 60)
    await _ensure_available(user_id)
    await _acquire_user(user_id)

    try:
        MAX_VISION_BYTES = 10 * 1024 * 1024
        try:
            data = await _read_upload_limited(file)
        except HTTPException as he:
            if he.status_code == 413:
                raise HTTPException(
                    status_code=422,
                    detail={"code": "PAYLOAD_TOO_LARGE", "message": "حجم تصویر نباید بیشتر از ۱۰ مگابایت باشد."},
                )
            raise
        finally:
            await file.close()

        if len(data) > MAX_VISION_BYTES:
            raise HTTPException(
                status_code=422,
                detail={"code": "PAYLOAD_TOO_LARGE", "message": "حجم تصویر نباید بیشتر از ۱۰ مگابایت باشد."},
            )

        try:
            kind, mime = _detect_media(data, file.content_type, file.filename)

        except HTTPException:
            raise HTTPException(
                status_code=422,
                detail={"code": "INVALID_IMAGE_TYPE", "message": "فقط فایل‌های تصویری (JPEG, PNG, WebP) مجاز هستند."},
            )

        if kind != "image":
            raise HTTPException(
                status_code=422,
                detail={"code": "INVALID_IMAGE_TYPE", "message": "فقط فایل‌های تصویری (JPEG, PNG, WebP) مجاز هستند."},
            )

        used, limit = await _consume_quota(user_id)
        medical_prompt = (
            f"[درخواست تحلیل بالینی/آموزشی دانشجو]\n{prompt}\n\n"
            "دستورالعمل: این تصویر را از دیدگاه آموزش پزشکی به شکل ساختارمند تحلیل کن: "
            "۱) مشاهدات آناتومیک/پاتولوژیک ۲) نکات کلیدی ۳) تشخیص‌های افتراقی آموزشی."
        )

        answer, tokens = await ask_ai(
            text=medical_prompt,
            image_bytes=data,
            image_mime=mime,
            history=[],
            uid=user_id,
        )

        return {
            "analysis": answer,
            "detected_structures": ["یافته‌های بالینی آموزشی در متن تشریح شده است"],
            "confidence_level": "educational_reference_only",
            "tokens_used": tokens,
        }
    except HTTPException:
        raise
    except AIError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error
    except Exception as error:
        logger.exception("Hoshyar vision request failed for user %s", user_id)
        raise HTTPException(
            status_code=502,
            detail="ارتباط با سرویس هوش مصنوعی ناموفق بود",
        ) from error
    finally:
        rel = ai_release_inflight(user_id)
        if asyncio.iscoroutine(rel):
            await rel



@router.post("/ask-media", dependencies=[Depends(rate_limit_dependency("ai_ask_media", 30, 60, by_user=True))])
async def ask_media(
    message: str = Form(default=""),
    file: UploadFile = File(...),
    conversation_id: str | None = Form(default=None),
    user=Depends(require_feature("ai_chat")),
):
    """Ask with image, PDF or audio."""

    user_id = user["id"]
    await rate_limit_user(user_id, "ai_ask_media", 30, 60)

    prompt = _validate_message(
        message,
        required=False,
    )

    config = await _ensure_available(
        user_id
    )

    await _acquire_user(user_id)

    try:
        try:
            data = await _read_upload_limited(
                file
            )
        finally:
            await file.close()

        kind, mime = _detect_media(
            data,
            file.content_type,
            file.filename,
        )

        fallback_names = {
            "image": "تصویر.jpg",
            "pdf": "سند.pdf",
            "audio": "صدای ضبط‌شده.webm",
        }

        filename = _clean_filename(
            file.filename,
            fallback_names[kind],
        )

        if (
            kind in {"pdf", "audio"}
            and config.get("provider") != "gemini"
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "پردازش PDF و صدا فقط "
                    "وقتی ارائه‌دهنده هوشیار "
                    "Gemini باشد در دسترس است"
                ),
            )

        active_reference = await _active_reference(
            user_id
        )

        media_bytes: bytes | None = data

        if kind == "pdf":
            active_reference = await _store_pdf_reference(
                user_id=user_id,
                config=config,
                data=data,
                filename=filename,
            )

            media_bytes = None

        elif (
            kind == "audio"
            and mime == "audio/ogg"
        ):
            converted = await _transcode_ogg_opus_to_wav(
                data
            )

            if not converted:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "این فرمت پیام صوتی "
                        "قابل پردازش نیست؛ "
                        "فایل MP3/WAV بفرستید "
                        "یا سؤال را تایپ کنید"
                    ),
                )

            media_bytes = converted
            mime = "audio/wav"

        default_prompts = {
            "image": (
                "این تصویر را دقیق بررسی کن؛ "
                "اگر سؤال درسی است آن را حل "
                "و پاسخ را توضیح بده."
            ),
            "pdf": (
                "این PDF را به‌عنوان سند "
                "مرجع فعال بررسی کن، موضوع "
                "و نکات اصلی آن را کوتاه "
                "معرفی کن."
            ),
            "audio": (
                "محتوای این فایل صوتی را "
                "درک کن و به سؤال یا درخواست "
                "مطرح‌شده در آن پاسخ بده."
            ),
        }

        provider_prompt = (
            prompt
            or default_prompts[kind]
        )

        labels = {
            "image": "تصویر",
            "pdf": "سند مرجع PDF",
            "audio": "فایل صوتی",
        }

        memory_label = (
            f"[{labels[kind]}: {filename}]"
        )

        if prompt:
            memory_label += f"\n{prompt}"

        used, limit = await _consume_quota(
            user_id
        )

        # انشعاب چندگفت‌وگو برای رسانه هم — همان قرارداد متن
        conv_id = (conversation_id or "").strip()
        if conv_id and conv_id != "legacy":
            conv_doc = await _load_conv(conv_id, user_id)
            result = await _ask_provider(
                user_id=user_id,
                prompt=provider_prompt,
                history_items=_conv_context_items(
                    conv_doc
                ),
                memory_label=memory_label,
                used=used,
                limit=limit,
                media_bytes=media_bytes,
                media_mime=mime,
                conv=(conv_id, conv_doc),
            )
        else:
            result = await _ask_provider(
                user_id=user_id,
                prompt=provider_prompt,
                history_items=(
                    await _get_history(
                        user_id
                    )
                ),
                memory_label=memory_label,
                used=used,
                limit=limit,
                media_bytes=media_bytes,
                media_mime=mime,
            )

        result["attachment"] = {
            "kind": kind,
            "name": filename,
            "mime": mime,
            "size_bytes": len(data),
            "reference_active": (
                kind == "pdf"
            ),
        }

        result["active_reference"] = (
            active_reference
        )

        # 👑 P1 — گفت‌وگوی رسانه‌ای هم رویداد روزانه دارد
        try:
            await db.prestige_event(user_id, "ai_daily")
        except Exception:
            pass

        return result

    except HTTPException:
        raise

    except AIError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error

    except Exception as error:
        logger.exception(
            "Hoshyar media request failed "
            "for user %s",
            user_id,
        )

        raise HTTPException(
            status_code=502,
            detail=(
                "پردازش فایل یا ارتباط "
                "با سرویس هوش مصنوعی "
                "ناموفق بود"
            ),
        ) from error

    finally:
        await ai_release_inflight(
            user_id
        )


@router.post("/reference", dependencies=[Depends(rate_limit_dependency("ai_ref", 15, 60, by_user=True))])
async def upload_reference(
    file: UploadFile = File(...),
    user=Depends(require_feature("ai_chat")),
):
    """Attach PDF without quota use."""

    user_id = user["id"]

    config = await _ensure_available(
        user_id
    )

    if config.get("provider") != "gemini":
        raise HTTPException(
            status_code=422,
            detail=(
                "سند مرجع فقط وقتی "
                "ارائه‌دهنده هوشیار Gemini "
                "باشد در دسترس است"
            ),
        )

    await _acquire_user(user_id)

    try:
        try:
            data = await _read_upload_limited(
                file
            )
        finally:
            await file.close()

        kind, _ = _detect_media(
            data,
            file.content_type,
            file.filename,
        )

        if kind != "pdf":
            raise HTTPException(
                status_code=415,
                detail=(
                    "برای سند مرجع فقط "
                    "فایل PDF مجاز است"
                ),
            )

        filename = _clean_filename(
            file.filename,
            "سند.pdf",
        )

        reference = await _store_pdf_reference(
            user_id=user_id,
            config=config,
            data=data,
            filename=filename,
        )

        return {
            "ok": True,
            "active_reference": reference,
        }

    except HTTPException:
        raise

    except AIError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error

    except Exception as error:
        logger.exception(
            "Reference upload failed "
            "for user %s",
            user_id,
        )

        raise HTTPException(
            status_code=502,
            detail="آپلود سند مرجع ناموفق بود",
        ) from error

    finally:
        await ai_release_inflight(
            user_id
        )


@router.delete("/reference")
async def clear_reference(
    user=Depends(get_current_user),
):
    user_id = user["id"]

    # گاردِ مخرب: پاک‌کردن حافظه/سندِ مرجع وسطِ یک پاسخِ در جریان (که
    # ممکن است در پراسسِ ربات باشد) باعث پاسخِ ناقص می‌شود ⇒ همان قفلِ
    # مشترک خوانده می‌شود، نه فقط setِ همین پراسس.
    if await ai_is_inflight(user_id):
        raise HTTPException(
            status_code=409,
            detail=(
                "پاسخ قبلی هنوز "
                "در حال آماده‌شدن است"
            ),
        )

    document = await db.ai_get_doc(
        user_id
    )

    config = await get_ai_config()

    await db.ai_clear_doc(
        user_id
    )

    await _delete_remote_reference(
        config,
        document,
    )

    return {
        "ok": True,
    }


@router.delete("/history")
async def clear_history(
    clear_reference: bool = False,
    user=Depends(get_current_user),
):
    user_id = user["id"]

    # گاردِ مخرب: پاک‌کردن حافظه/سندِ مرجع وسطِ یک پاسخِ در جریان (که
    # ممکن است در پراسسِ ربات باشد) باعث پاسخِ ناقص می‌شود ⇒ همان قفلِ
    # مشترک خوانده می‌شود، نه فقط setِ همین پراسس.
    if await ai_is_inflight(user_id):
        raise HTTPException(
            status_code=409,
            detail=(
                "پاسخ قبلی هنوز "
                "در حال آماده‌شدن است"
            ),
        )

    await _clear_memory(
        user_id
    )

    reference_cleared = False

    if clear_reference:
        document = await db.ai_get_doc(
            user_id
        )

        config = await get_ai_config()

        await db.ai_clear_doc(
            user_id
        )

        await _delete_remote_reference(
            config,
            document,
        )

        reference_cleared = True

    return {
        "ok": True,
        "reference_cleared": (
            reference_cleared
        ),
    }


@router.post("/report")
async def report(
    body: ReportRequest,
    user=Depends(get_current_user),
):
    database_user = (
        user.get("_db") or {}
    )

    await db.ai_log_report(
        user["id"],
        str(
            database_user.get("name")
            or ""
        ),
        body.question.strip(),
        body.answer.strip(),
    )

    return {
        "ok": True,
    }


# ══════════════════════════════════════════════════════════════
#  🎨 تولید تصویر با Gemini — همان زیرساخت هوشیار:
#  ban/enabled/api_key (get_ai_config) + قفل سراسری ai_inflight +
#  سهمیه‌ی روزانه‌ی مستقل تصویر. کلید API هرگز از این لایه بیرون
#  نمی‌رود؛ تصویر به‌صورت base64 یک‌بارمصرف برمی‌گردد (بدون فایلِ
#  ماندگار روی سرور ⇒ بدون نیاز به cleanup).
# ══════════════════════════════════════════════════════════════

_IMAGE_ERR_STATUS = {
    'GEMINI_SAFETY_BLOCK': 422,
    'GEMINI_INVALID_REQUEST': 422,
    'GEMINI_RATE_LIMIT': 429,
    'GEMINI_TIMEOUT': 504,
    'GEMINI_UNAVAILABLE': 502,
    'GEMINI_AUTH_ERROR': 503,
    'IMAGE_PARSE_FAILED': 502,
    'IMAGE_STORAGE_FAILED': 500,
}


class ImageGenBody(BaseModel):
    prompt: str = Field(..., description="توضیح تصویر")
    aspect_ratio: str = Field('1:1', description='مثلاً 1:1 یا 16:9')


@router.post("/generate-image", dependencies=[Depends(rate_limit_dependency("ai_image", 20, 3600, by_user=True))])
async def generate_image_ep(body: ImageGenBody,
                            user=Depends(require_feature("ai_image"))):
    import time as _time
    import uuid as _uuid
    uid = user["id"]
    request_id = f"imggen_{_uuid.uuid4().hex[:12]}"

    prompt = (body.prompt or "").strip()
    if not (IMAGE_PROMPT_MIN <= len(prompt) <= IMAGE_PROMPT_MAX):
        raise HTTPException(
            status_code=422,
            detail=(f"توضیح تصویر باید بین {IMAGE_PROMPT_MIN} و "
                    f"{IMAGE_PROMPT_MAX} نویسه باشد"))
    aspect_ratio = (body.aspect_ratio or "1:1").strip()
    if aspect_ratio not in IMAGE_ASPECT_RATIOS:
        raise HTTPException(
            status_code=422,
            detail="نسبت تصویر معتبر نیست — یکی از: "
                   + "، ".join(IMAGE_ASPECT_RATIOS))

    config = await _ensure_available(uid)
    if not config.get("image_enabled"):
        raise HTTPException(
            status_code=503, detail="تولید تصویر فعلاً غیرفعال است")
    effective_key = config.get("image_api_key") or config.get("api_key") or ""
    effective_model = config.get("image_model") or "gemini-3.1-flash-lite-image"
    effective_provider = config.get("image_provider") or "gemini"
    if not effective_key:
        raise HTTPException(status_code=503, detail="کلید API برای ساخت تصویر تنظیم نشده — از پنل مدیریت کلید مربوطه را وارد کن")

    limit = max(0, int(config.get("image_daily_limit") or 0))
    today = today_tehran().isoformat()
    used = await db.ai_image_used_today(uid, today)
    is_vip = uid == int(os.getenv("ADMIN_ID", "0"))
    if limit and not is_vip and used >= limit:
        raise HTTPException(
            status_code=429,
            detail=f"سهمیه روزانه ساخت تصویر تمام شده است ({used}/{limit})")

    # یک عملیات AI در لحظه — همان قفل مشترک ربات/مینی‌اپ
    await _acquire_user(uid)
    started = _time.monotonic()
    try:
        try:
            # ⭐ م7 — ساخت تصویر با فال‌بکِ کلید بعدی (+ رزولوشن م8)
            _img_size = config.get("image_size") or "1K"
            async def _gen_image_once(api_key: str) -> dict:
                return await generate_image(
                    api_key, effective_model, prompt,
                    aspect_ratio, provider=effective_provider,
                    image_size=_img_size,
                    provider_config={
                        'flow_email': config.get('flow_email') or '',
                        'flow_base': config.get('flow_base') or '',
                        'web2api_base': config.get('web2api_base') or '',
                    })
            res = await run_with_key_failover(
                effective_provider,
                config.get("image_api_key_list") or [effective_key],
                _gen_image_once,
                label="image",
            )
        except AiImageError as e:
            logger.warning(
                "IMAGE_GENERATION_FAILED rid=%s uid=%s model=%s code=%s "
                "latency_ms=%s", request_id, uid,
                config.get("image_model"), e.code,
                int((_time.monotonic() - started) * 1000))
            raise HTTPException(
                status_code=_IMAGE_ERR_STATUS.get(e.code, 502),
                detail=e.user_message)
        # سهمیه فقط پس از موفقیت مصرف می‌شود (شکست provider = سهمیه سالم)
        used_after = used + 1
        if limit or is_vip:
            try:
                used_after = await db.ai_image_inc(uid, today)
            except Exception:
                logger.exception("ثبت مصرف تصویر ناموفق بود rid=%s",
                                 request_id)
        latency_ms = int((_time.monotonic() - started) * 1000)
        # prompt کاربر لاگ نمی‌شود (حریم خصوصی) — فقط متادیتا
        logger.info(
            "IMAGE_GENERATION_OK rid=%s uid=%s model=%s latency_ms=%s "
            "bytes_b64=%s", request_id, uid, config.get("image_model"),
            latency_ms, len(res["data_b64"]))
        return {
            "ok": True,
            "image": res["data_b64"],
            "mime": res["mime"],
            "model": config.get("image_model"),
            "aspect_ratio": aspect_ratio,
            "usage": {
                "used_today": used_after,
                "daily_limit": limit,
                "remaining": (max(0, limit - used_after) if limit
                              else None),
                "unlimited": limit == 0 or is_vip,
            },
        }
    finally:
        await ai_release_inflight(uid)


# ═══════════════════════════════════════════════════════════════
#  🎨 فاز ۱ — تولید تصویر ناهمزمان (job) + گالری شخصی
# ═══════════════════════════════════════════════════════════════


class ImageJobBody(BaseModel):
    prompt: str = Field(min_length=IMAGE_PROMPT_MIN, max_length=IMAGE_PROMPT_MAX)
    aspect_ratio: str = Field(default="1:1", max_length=8)


def _admin_uid() -> int:
    try:
        return int(os.getenv("ADMIN_ID", "0") or 0)
    except (TypeError, ValueError):
        return 0


# 🔔 خطاهای تصویر که فقط ادمین می‌تواند رفعشان کند (اشتراک/کلید/سلامت provider)
# — به صف bot_notifications (admin_notice) می‌روند و ربات تحویل می‌دهد؛
# هرزنامه‌بند: هر کد حداکثر هر ۳۰ دقیقه یک اعلان.
_IMG_ADMIN_NOTIFY_CODES = {
    "FLOW_NO_SUB": "اشتراک useapi/Flow تمام یا غیرفعال شده — از useapi.net تمدید کن یا provider تصویر را در پنل عوض کن.",
    "FLOW_NO_EMAIL": "ایمیل اکانت Flow در پنل مدیریت تنظیم نشده است.",
    "FLOW_UNHEALTHY": "سلامت useapi/Flow تأیید نشد — توکن/ایمیل/دسترسی سرور به api.useapi.net را بررسی کن.",
    "WEB2API_UNHEALTHY": "پل WebAI2API سالم نیست — سرویس پل، لاگین اکانت و آدرس WEB2API_BASE را بررسی کن.",
    "IMAGE_AUTH_ERROR": "کلید provider تصویر نامعتبر است — از پنل مدیریت کلید مربوطه را بروزرسانی کن.",
}
_IMG_ADMIN_NOTIFY_MIN_GAP = 1800.0
_img_admin_notify_last: dict[str, float] = {}


async def _notify_image_admin(code: str) -> None:
    hint = _IMG_ADMIN_NOTIFY_CODES.get(code)
    if not hint or not ADMIN_ID:
        return
    import time as _t
    now = _t.monotonic()
    if now - _img_admin_notify_last.get(code, 0.0) < _IMG_ADMIN_NOTIFY_MIN_GAP:
        return
    _img_admin_notify_last[code] = now
    try:
        await db.bot_notifs.insert_one({
            "type": "admin_notice",
            "chat_id": ADMIN_ID,
            "text": (f"⚠️ <b>ساخت تصویر هوشیار مشکل دارد</b>\n"
                     f"کد: <code>{code}</code>\n{hint}"),
            "sent": False,
            "created_at": utc_now_iso(),
        })
    except Exception:
        logger.warning("image admin notify failed code=%s", code)


async def _run_image_job(job_id: str, uid: int, prompt: str, aspect_ratio: str,
                         source: str) -> None:
    """کارگر پس‌زمینه: سلامت provider → ارتقای پرامپت → تولید → ذخیرهٔ پایدار."""
    import base64 as _b64
    import time as _time
    started = _time.monotonic()
    try:
        await image_jobs.mark_running(job_id)
        config = await get_ai_config()
        if not config.get("enabled"):
            await image_jobs.mark_failed(job_id, "AI_DISABLED", "هوشیار فعلاً غیرفعال است")
            return
        if not config.get("image_enabled"):
            await image_jobs.mark_failed(job_id, "IMAGE_DISABLED", "تولید تصویر فعلاً غیرفعال است")
            return
        provider = config.get("image_provider") or "gemini"
        model = config.get("image_model") or ""
        keys = config.get("image_api_key_list") or ([config.get("image_api_key")] if config.get("image_api_key") else [])
        key = keys[0] if keys else ""
        if not key:
            await image_jobs.mark_failed(job_id, "IMAGE_AUTH_ERROR", "کلید ساخت تصویر تنظیم نشده است")
            return
        if provider == "flow" and not (config.get("flow_email") or "").strip():
            await image_jobs.mark_failed(job_id, "FLOW_NO_EMAIL", "ایمیل اکانت Flow تنظیم نشده است")
            return

        # 🩺 سلامت provider (flow / web2api) — ناسالم = job ناموفق با پیام شفاف
        if provider == "flow":
            ok, detail = await flow_provider_health(key, config.get("flow_email") or "",
                                                    config.get("flow_base") or "")
            if not ok:
                await image_jobs.mark_failed(
                    job_id, "FLOW_UNHEALTHY",
                    "سرویس تصویر موقتاً در دسترس نیست — کمی بعد دوباره امتحان کن.")
                logger.warning("image job %s provider unhealthy: %s", job_id, detail)
                await _notify_image_admin("FLOW_UNHEALTHY")
                return
        elif provider == "web2api":
            info = await web2api_provider_info(key, config.get("web2api_base") or "")
            if not info.get("ok"):
                await image_jobs.mark_failed(
                    job_id, "WEB2API_UNHEALTHY",
                    "سرویس تصویر موقتاً در دسترس نیست — کمی بعد دوباره امتحان کن.")
                logger.warning("image job %s web2api unhealthy: %s",
                               job_id, info.get("detail"))
                await _notify_image_admin("WEB2API_UNHEALTHY")
                return

        # ✍️ ارتقای پرامپت فارسی → انگلیسی توصیفی (شکست = پرامپت اصلی)
        prompt_final = prompt
        try:
            prompt_final, _enh = await enhance_image_prompt(
                prompt, config.get("api_key") or "", config.get("model") or "",
                enabled=bool(config.get("image_prompt_enhance", True)))
        except Exception:
            prompt_final = prompt
        await image_jobs.mark_running(job_id, prompt_final=prompt_final)

        pcfg = {
            "flow_email": config.get("flow_email") or "",
            "flow_base": config.get("flow_base") or "",
            "web2api_base": config.get("web2api_base") or "",
        }

        async def _gen_once(k: str) -> dict:
            return await generate_image(
                k, model, prompt_final, aspect_ratio,
                provider=provider,
                image_size=config.get("image_size") or "1K",
                provider_config=pcfg)

        res = await run_with_key_failover(provider, keys, _gen_once, label="image-job")
        img_bytes = _b64.b64decode(res["data_b64"])
        mime = res.get("mime") or "image/jpeg"
        path = image_jobs.file_path_for(job_id, mime)
        size = await asyncio.to_thread(image_jobs.write_image_file_sync, path, img_bytes)
        await image_jobs.mark_done(job_id, path.name, mime, size, prompt_final=prompt_final)
        logger.info("IMAGE_JOB_OK rid=%s uid=%s provider=%s latency_ms=%s bytes=%s",
                    job_id, uid, provider, int((_time.monotonic() - started) * 1000), size)
    except AiImageError as e:
        logger.warning("IMAGE_JOB_FAILED rid=%s uid=%s code=%s", job_id, uid, e.code)
        await image_jobs.mark_failed(job_id, e.code, e.user_message)
        await _notify_image_admin(e.code)
    except asyncio.CancelledError:
        await image_jobs.mark_failed(job_id, "IMAGE_CANCELLED", "عملیات لغو شد")
        raise
    except Exception:
        logger.exception("IMAGE_JOB_CRASH rid=%s uid=%s", job_id, uid)
        await image_jobs.mark_failed(job_id, "IMAGE_CRASH", "خطای غیرمنتظره — دوباره تلاش کن.")
    finally:
        await ai_release_inflight(uid)


@router.post("/generate-image-job",
             dependencies=[Depends(rate_limit_dependency("ai_image", 20, 3600, by_user=True))])
async def generate_image_job_ep(body: ImageJobBody, user=Depends(require_feature("ai_image"))):
    """🎨 شروع job تولید تصویر — فوراً job_id می‌دهد؛ نتیجه با GET /image-jobs/{id}."""
    uid = user["id"]
    prompt = (body.prompt or "").strip()
    aspect_ratio = (body.aspect_ratio or "1:1").strip()
    if aspect_ratio not in IMAGE_ASPECT_RATIOS:
        raise HTTPException(status_code=422, detail="نسبت تصویر معتبر نیست")

    config = await _ensure_available(uid)
    if not config.get("image_enabled"):
        raise HTTPException(status_code=503, detail="تولید تصویر فعلاً غیرفعال است")
    effective_key = config.get("image_api_key") or config.get("api_key") or ""
    if not effective_key:
        raise HTTPException(status_code=503,
                            detail="کلید ساخت تصویر تنظیم نشده — از پنل مدیریت کلید مربوطه را وارد کن")

    limit = max(0, int(config.get("image_daily_limit") or 0))
    today = today_tehran().isoformat()
    used = await db.ai_image_used_today(uid, today)
    is_admin = uid == _admin_uid()
    if limit and not is_admin and used >= limit:
        raise HTTPException(status_code=429,
                            detail=f"سهمیه روزانه ساخت تصویر تمام شده است ({used}/{limit})")

    # یک عملیات AI در لحظه برای هر کاربر (همان قفل مشترک ربات/وب)
    await _acquire_user(uid)
    job_id = await image_jobs.create_job(
        uid, "web", prompt, config.get("image_model") or "",
        aspect_ratio, config.get("image_provider") or "gemini")
    task = asyncio.create_task(_run_image_job(job_id, uid, prompt, aspect_ratio, "web"))
    setattr(task, "_hz_image_job", job_id)  # نشانهٔ اشکال‌زدایی
    return {
        "ok": True,
        "job_id": job_id,
        "status": "queued",
        "usage": {
            "used_today": used,
            "daily_limit": limit,
            "remaining": (max(0, limit - used) if limit else None),
            "unlimited": limit == 0 or is_admin,
        },
    }


@router.get("/image-jobs/{job_id}")
async def image_job_status_ep(job_id: str, user=Depends(get_current_user)):
    uid = user["id"]
    d = await image_jobs.get_job(job_id)
    if not d:
        raise HTTPException(status_code=404, detail="job پیدا نشد")
    if int(d.get("user_id") or 0) != uid and uid != _admin_uid():
        raise HTTPException(status_code=404, detail="job پیدا نشد")
    out = image_jobs.job_to_public(d)
    if out["status"] == "done" and out["has_file"]:
        out["file_url"] = f"/api/ai/image-jobs/{job_id}/file"
    return out


@router.get("/image-jobs")
async def image_jobs_gallery_ep(user=Depends(get_current_user), page: int = 1, limit: int = 12):
    """🖼 گالری شخصی تصویرهای ساخته‌شدهٔ کاربر (جدیدترین اول)."""
    data = await image_jobs.list_user_jobs(user["id"], page=page, limit=limit)
    for it in data.get("items", []):
        if it["status"] == "done" and it["has_file"]:
            it["file_url"] = f"/api/ai/image-jobs/{it['job_id']}/file"
    return data


@router.get("/image-jobs/{job_id}/file")
async def image_job_file_ep(job_id: str, user=Depends(get_current_user)):
    uid = user["id"]
    got = await image_jobs.get_job_file_bytes(job_id, uid, is_admin=(uid == _admin_uid()))
    if not got:
        raise HTTPException(status_code=404, detail="فایل تصویر پیدا نشد")
    data, mime = got
    from fastapi.responses import Response as _Resp
    return _Resp(
        content=data,
        media_type=mime,
        headers={
            "Cache-Control": "private, max-age=31536000, immutable",
            "Content-Disposition": f'inline; filename="{job_id}"',
        },
    )



# ══════════════════════════════════════════════════
# ⭐ م9 — تماس صوتی زنده با هوشیار (Gemini Live API / BidiGenerateContent)
# ══════════════════════════════════════════════════

async def _authenticate_live_ws(websocket: WebSocket) -> dict | None:
    """احراز هویت اتصال WebSocket تماس صوتی زنده (از MiniApp یا WebAdmin)."""
    # 📱 نشست طولانی مینیاپ — initData یک ساعت بعد از باز شدن منقضی میشود
    app_tok = (
        websocket.query_params.get("app_session")
        or websocket.headers.get("x-app-session")
        or ""
    ).strip()
    if app_tok:
        try:
            from backend.api.auth import resolve_web_user_session
            sess = await resolve_web_user_session(app_tok)
            if sess:
                uid = int(sess.get("uid") or 0)
                db_user = await db.get_user(uid)
                if db_user and db_user.get("approved") and not db_user.get("suspended"):
                    return {"id": uid, "name": db_user.get("name", ""), "_db": db_user}
        except Exception:
            pass

    init_data = (
        websocket.query_params.get("init_data")
        or websocket.headers.get("x-init-data")
        or ""
    ).strip()
    if init_data:
        try:
            tg_user = verify_telegram_init_data(init_data)
            uid = int(tg_user["id"])
            db_user = await db.get_user(uid)
            if not db_user and uid == ADMIN_ID:
                db_user = {"user_id": uid, "name": tg_user.get("first_name", "ادمین"), "approved": True}
            if not db_user or (not db_user.get("approved") and uid != ADMIN_ID) or db_user.get("suspended"):
                return None
            return {"id": uid, "name": db_user.get("name") or tg_user.get("first_name") or "", "_db": db_user}
        except Exception:
            return None

    # 🌐 نشست وب دانشجویی (hu_session / hy_student_session)
    hu_tok = (websocket.cookies.get("hu_session") or "").strip()
    if hu_tok:
        try:
            from backend.api.auth import resolve_web_user_session
            sess = await resolve_web_user_session(hu_tok)
            if sess:
                uid = int(sess.get("uid") or 0)
                if uid == 99999999 and os.getenv("DEMO_SESSIONS", "").strip() == "1":
                    return {"id": uid, "name": "دکتر علی رضایی", "_db": {"user_id": uid, "name": "دکتر علی رضایی", "approved": True, "subscription_active": True}}
                db_user = await db.get_user(uid)
                if db_user and db_user.get("approved") and not db_user.get("suspended") and not db_user.get("blacklisted"):
                    return {"id": uid, "name": db_user.get("name", ""), "_db": db_user}
        except Exception:
            pass

    legacy_tok = (websocket.cookies.get("hy_student_session") or "").strip()
    if legacy_tok:
        try:
            from backend.api.auth import resolve_student_legacy_session
            sess = await resolve_student_legacy_session(legacy_tok)
            if sess:
                uid = int(sess.get("uid") or 0)
                db_user = await db.get_user(uid)
                if db_user and db_user.get("approved") and not db_user.get("suspended") and not db_user.get("blacklisted"):
                    return {"id": uid, "name": db_user.get("name", ""), "_db": db_user}
        except Exception:
            pass

    cookie_tok = websocket.cookies.get(WA_SESSION_COOKIE, "")
    if cookie_tok:
        try:
            sess = await resolve_web_session(cookie_tok)
            if sess:
                uid = int(sess["uid"])
                db_user = await db.get_user(uid)
                if not db_user and uid == ADMIN_ID:
                    db_user = {"user_id": uid, "name": "ادمین ارشد", "approved": True}
                if not db_user or (not db_user.get("approved") and uid != ADMIN_ID) or db_user.get("suspended"):
                    return None
                return {"id": uid, "name": db_user.get("name", ""), "_db": db_user, "_wa_session": sess}
        except Exception:
            return None
    return None


@router.get("/live/config")
async def get_live_config_ep(user=Depends(get_current_user)):
    """🎙 م9 — وضعیت، مدل‌ها، صداها و سهمیه‌ی تماس صوتی زنده برای مینی‌اپ/وب."""
    uid = int(user["id"])
    cfg = await get_ai_config()
    today = today_tehran().isoformat()
    used_sec = await db.ai_live_seconds_used_today(uid, today)
    daily_min = int(cfg.get("live_daily_minutes") if cfg.get("live_daily_minutes") is not None else 15)
    daily_limit_sec = max(0, daily_min * 60)
    is_vip = (uid == ADMIN_ID)
    unlimited = is_vip or daily_limit_sec == 0
    rem_sec = None if unlimited else max(0, daily_limit_sec - used_sec)
    return {
        "enabled": bool(cfg.get("enabled") and cfg.get("live_enabled", True)),
        "live_enabled": bool(cfg.get("live_enabled", True)),
        "model": cfg.get("live_model") or DEFAULT_LIVE_MODEL,
        "voice": cfg.get("live_voice") or cfg.get("tts_voice") or "Sulafat",
        "thinking_level": cfg.get("live_thinking_level") or "low",
        "target_language": cfg.get("live_target_language") or "fa",
        "max_session_sec": int(cfg.get("live_max_session_sec") or 300),
        "models": [
            {"id": mid, "label": label, "free": free}
            for mid, label, free in LIVE_MODEL_CATALOG
        ],
        "voices": [
            {"id": v, "label": f"{v} — {d}"}
            for v, d in PREBUILT_TTS_VOICES.items()
        ],
        "thinking_levels": list(LIVE_THINKING_LEVELS),
        "translate_languages": [
            {"code": c, "label": lbl}
            for c, lbl in LIVE_TRANSLATE_LANGUAGES
        ],
        "usage": {
            "used_today_sec": used_sec,
            "daily_limit_sec": daily_limit_sec,
            "remaining_sec": rem_sec,
            "unlimited": unlimited,
        },
    }


@router.websocket("/live/ws")
async def live_voice_ws_ep(websocket: WebSocket):
    """🎙 م9 — بریج دوطرفه‌ی WebSocket تماس صوتی زنده با Google Gemini Live API.

    پروتکل کلاینت → سرور:
      • {"type": "audio", "data": "<base64 PCM16 16kHz>", "mimeType": "audio/pcm;rate=16000"}
      • {"type": "text", "text": "..."}
      • {"type": "ping"}
      • {"type": "stop"}

    پروتکل سرور → کلاینت:
      • {"type": "ready", "model": "...", "voice": "...", "max_session_sec": 300}
      • {"type": "audio", "data": "<base64 PCM16 24kHz>", "mimeType": "audio/pcm;rate=24000"}
      • {"type": "input_transcript", "text": "..."}
      • {"type": "output_transcript", "text": "..."}
      • {"type": "interrupted"}
      • {"type": "turn_state", "turn_complete": true, "interaction_status": "IDLE"}
      • {"type": "tool_call", "calls": [...]}
      • {"type": "error", "message": "..."}
    """
    import array as _array
    import base64 as _b64
    import json as _json
    import time as _time

    def _pcm16_rms(pcm_bytes: bytes) -> float:
        if not pcm_bytes or len(pcm_bytes) < 2:
            return 0.0
        n_bytes = len(pcm_bytes) - (len(pcm_bytes) % 2)
        if n_bytes <= 0:
            return 0.0
        arr = _array.array("h")
        arr.frombytes(pcm_bytes[:n_bytes])
        if not arr:
            return 0.0
        step = max(1, len(arr) // 160)
        sq = 0
        cnt = 0
        for i in range(0, len(arr), step):
            v = int(arr[i])
            sq += v * v
            cnt += 1
        return (sq / float(cnt)) ** 0.5 if cnt else 0.0

    await websocket.accept()
    user = await _authenticate_live_ws(websocket)
    if not user:
        await websocket.send_json({"type": "error", "message": "احراز هویت نامعتبر است؛ لطفاً صفحه را دوباره باز کنید."})
        await websocket.close(code=4401)
        return

    uid = int(user["id"])
    is_admin = (uid == ADMIN_ID) or bool(user.get("_wa_session"))
    if await db.ai_is_banned(uid) and not is_admin:
        await websocket.send_json({"type": "error", "message": "دسترسی شما به هوشیار محدود شده است."})
        await websocket.close(code=4403)
        return

    cfg = await get_ai_config()
    if (not cfg.get("enabled") or not cfg.get("live_enabled", True)) and not is_admin:
        await websocket.send_json({"type": "error", "message": "تماس صوتی زنده‌ی هوشیار فعلاً غیرفعال است."})
        await websocket.close(code=4403)
        return

    today = today_tehran().isoformat()
    used_sec = await db.ai_live_seconds_used_today(uid, today)
    daily_min = int(cfg.get("live_daily_minutes") if cfg.get("live_daily_minutes") is not None else 15)
    daily_limit_sec = max(0, daily_min * 60)
    if daily_limit_sec > 0 and not is_admin and used_sec >= daily_limit_sec:
        await websocket.send_json({
            "type": "error",
            "message": f"سهمیه روزانه تماس صوتی زنده شما ({daily_min} دقیقه) تمام شده است.",
        })
        await websocket.close(code=4429)
        return

    req_model = (websocket.query_params.get("model") or "").strip()
    req_voice = (websocket.query_params.get("voice") or "").strip()
    req_lang = (websocket.query_params.get("target_language") or "").strip()
    req_thinking = (websocket.query_params.get("thinking_level") or "").strip().lower()
    use_binary_out = (websocket.query_params.get("binary") or "").strip().lower() in ("1", "true", "yes")

    valid_live_models = {m[0] for m in LIVE_MODEL_CATALOG}
    effective_model = (
        req_model if (req_model in valid_live_models or (is_admin and req_model.startswith("gemini")))
        else (cfg.get("live_model") or DEFAULT_LIVE_MODEL)
    )
    effective_voice = (
        req_voice if req_voice in PREBUILT_TTS_VOICES
        else (cfg.get("live_voice") or cfg.get("tts_voice") or "Sulafat")
    )
    effective_thinking = (
        req_thinking if req_thinking in LIVE_THINKING_LEVELS
        else (cfg.get("live_thinking_level") or "low")
    )
    effective_lang = req_lang or cfg.get("live_target_language") or "fa"
    max_session_sec = int(cfg.get("live_max_session_sec") or 300)
    if daily_limit_sec > 0 and not is_admin:
        max_session_sec = min(max_session_sec, max(30, daily_limit_sec - used_sec))

    # ساخت پرامپت سیستمی شخصی‌سازی‌شده با مشخصات دانشجو
    db_u = user.get("_db") or {}
    student_ctx = ""
    if db_u.get("name"):
        student_ctx = (
            f"\n\n[مشخصات دانشجوی مخاطب: نام: {db_u.get('name')} | "
            f"گروه: {db_u.get('group', '—')} | ورودی: {db_u.get('intake', '—')}]"
        )
    notes = db_u.get("ai_profile_notes") or []
    if notes and isinstance(notes, list):
        student_ctx += "\n[نکات ذخیره‌شده از دانشجو: " + " ؛ ".join(str(x) for x in notes[:10]) + "]"

    setup_msg = build_live_setup_message(
        model=effective_model,
        system_prompt=(cfg.get("voice_system_prompt") or DEFAULT_VOICE_PROMPT) + student_ctx,
        voice=effective_voice,
        thinking_level=effective_thinking,
        target_language=effective_lang,
        uid=uid,
        include_tools=('translate' not in effective_model.lower()),
        temperature=cfg.get("live_temperature", DEFAULT_LIVE_TEMPERATURE),
    )

    keys = (cfg.get("vault_multi") or {}).get("gemini") or cfg.get("live_api_key_list") or []
    google_ws = None
    started_at = _time.monotonic()
    user_transcript_buf: list[str] = []
    raw_user_stt_buf: list[str] = []
    model_transcript_buf: list[str] = []
    model_turn_active: bool = False
    tool_call_pending: bool = False
    completed_model_turns: int = 0
    voiced_frames_since_last_turn: int = 0
    user_spoke_since_last_turn: bool = False
    server_speaker_busy_until: float = 0.0
    server_echo_guard_until: float = 0.0
    dropping_unsolicited_turn: bool = False

    try:
        try:
            google_ws, init_evs, _active_key = await connect_gemini_live_with_failover(
                effective_model, setup_msg, keys
            )
        except Exception as e:
            await websocket.send_json({"type": "error", "message": str(e)[:240]})
            await websocket.close(code=4502)
            return

        connected_model = getattr(google_ws, "live_model", None) or effective_model
        is_persian_lock = ("translate" not in connected_model.lower()) and (effective_lang == "fa")
        await websocket.send_json({
            "type": "ready",
            "model": connected_model,
            "requested_model": effective_model,
            "voice": effective_voice,
            "thinking_level": effective_thinking,
            "target_language": effective_lang,
            "max_session_sec": max_session_sec,
        })
        for ev in init_evs:
            if ev.get("type") != "ready":
                await websocket.send_json(ev)

        async def _client_to_google():
            nonlocal model_turn_active, dropping_unsolicited_turn
            nonlocal voiced_frames_since_last_turn, user_spoke_since_last_turn
            nonlocal server_speaker_busy_until, server_echo_guard_until
            while True:
                if _time.monotonic() - started_at > max_session_sec:
                    await websocket.send_json({
                        "type": "session_limit",
                        "message": "مدت زمان مجاز این تماس به پایان رسید.",
                    })
                    break
                if hasattr(websocket, "receive"):
                    ws_frame = await websocket.receive()
                    if ws_frame.get("type") == "websocket.disconnect":
                        break
                    raw_bytes = ws_frame.get("bytes")
                    if raw_bytes:
                        now_m = _time.monotonic()
                        # م9.7 — سپر ضد اکوی اسپیکر: تا زمانی که صدای هوشیار در حال پخش است (+ دنباله اکو)،
                        # سکوت دیجیتال خالص ارسال می‌شود تا صدای اسپیکر گوشی وارد میکروفون نشود و لوپ «سلام» ایجاد نکند
                        if model_turn_active or now_m < server_echo_guard_until:
                            silent_bytes = b"\x00" * len(raw_bytes)
                            b64_data = _b64.b64encode(silent_bytes).decode("ascii")
                        else:
                            if _pcm16_rms(raw_bytes) >= 65.0:
                                voiced_frames_since_last_turn += 1
                                user_spoke_since_last_turn = True
                            b64_data = _b64.b64encode(raw_bytes).decode("ascii")
                        await google_ws.send(_json.dumps({
                            "realtimeInput": {
                                "audio": {
                                    "data": b64_data,
                                    "mimeType": "audio/pcm;rate=16000",
                                }
                            }
                        }))
                        continue
                    raw_client = ws_frame.get("text") or ""
                else:
                    raw_client = await websocket.receive_text()

                if not raw_client:
                    continue
                try:
                    msg = _json.loads(raw_client)
                except Exception:
                    continue
                if not isinstance(msg, dict):
                    continue
                mtype = msg.get("type")
                if mtype == "audio":
                    b64_data = msg.get("data") or ""
                    mime = msg.get("mimeType") or "audio/pcm;rate=16000"
                    if b64_data:
                        now_m = _time.monotonic()
                        try:
                            pcm_in = _b64.b64decode(b64_data)
                        except Exception:
                            pcm_in = b""
                        if model_turn_active or now_m < server_echo_guard_until:
                            silent_bytes = b"\x00" * (len(pcm_in) or 1280)
                            b64_data = _b64.b64encode(silent_bytes).decode("ascii")
                        elif pcm_in and _pcm16_rms(pcm_in) >= 65.0:
                            voiced_frames_since_last_turn += 1
                            user_spoke_since_last_turn = True
                        await google_ws.send(_json.dumps({
                            "realtimeInput": {
                                "audio": {
                                    "data": b64_data,
                                    "mimeType": mime,
                                }
                            }
                        }))
                elif mtype == "barge_in":
                    # م9.7 — کاربر دکمه «قطع صحبت هوشیار» را زد: باز کردن فوری قفل نوبت و میکروفون
                    model_turn_active = False
                    dropping_unsolicited_turn = False
                    server_speaker_busy_until = 0.0
                    server_echo_guard_until = 0.0
                    user_spoke_since_last_turn = True
                elif mtype == "audio_stream_end":
                    # م9.5 — اعلام پایان استریم میکروفون (هنگام Mute کردن توسط کاربر) برای پاسخ فوری جمینی
                    try:
                        await google_ws.send(_json.dumps({
                            "realtimeInput": {
                                "audioStreamEnd": True,
                            }
                        }))
                    except Exception:
                        pass
                elif mtype == "video":
                    b64_data = msg.get("data") or ""
                    mime = msg.get("mimeType") or "image/jpeg"
                    if b64_data and "translate" not in connected_model.lower():
                        await google_ws.send(_json.dumps({
                            "realtimeInput": {
                                "video": {
                                    "data": b64_data,
                                    "mimeType": mime,
                                }
                            }
                        }))
                elif mtype == "text":
                    txt = (msg.get("text") or "").strip()
                    if txt and "translate" not in connected_model.lower():
                        model_turn_active = False
                        dropping_unsolicited_turn = False
                        server_speaker_busy_until = 0.0
                        server_echo_guard_until = 0.0
                        user_spoke_since_last_turn = True
                        user_transcript_buf.append(txt)
                        await google_ws.send(_json.dumps({
                            "clientContent": {
                                "turns": [
                                    {
                                        "role": "user",
                                        "parts": [{"text": txt[:2000]}],
                                    }
                                ],
                                "turnComplete": True,
                            }
                        }))
                elif mtype == "ping":
                    await websocket.send_json({"type": "pong"})
                elif mtype == "stop":
                    break

        async def _restore_and_push_persian_user_transcript(raw_foreign: str, reply_ctx: str):
            try:
                fixed = await repair_foreign_stt_to_persian(
                    raw_foreign,
                    reply_context=reply_ctx,
                    api_key=_active_key or "",
                )
                if fixed:
                    await websocket.send_json({
                        "type": "user_transcript_override",
                        "text": fixed,
                    })
                    try:
                        await _remember(uid, "user", f"[🎙 تماس زنده] {fixed[:1000]}")
                    except Exception:
                        pass
            except Exception:
                pass

        async def _google_to_client():
            nonlocal model_turn_active, tool_call_pending, completed_model_turns
            nonlocal voiced_frames_since_last_turn, user_spoke_since_last_turn
            nonlocal server_speaker_busy_until, server_echo_guard_until
            nonlocal dropping_unsolicited_turn
            async for raw_srv in google_ws:
                evs = parse_live_server_message(raw_srv)
                for ev in evs:
                    etype = ev.get("type")
                    if etype == "interrupted":
                        model_turn_active = False
                        dropping_unsolicited_turn = False
                        server_speaker_busy_until = 0.0
                        server_echo_guard_until = 0.0
                        await websocket.send_json(ev)
                        continue

                    if etype == "input_transcript" and ev.get("text"):
                        now_m = _time.monotonic()
                        # م9.7 — حذف کامل زیرنویس‌های کاذب ناشی از اکوی اسپیکر یا نویز سکوت بین دو نوبت
                        if (
                            model_turn_active
                            or now_m < server_echo_guard_until
                            or (completed_model_turns > 0 and not user_spoke_since_last_turn)
                        ):
                            continue
                        if is_persian_lock:
                            raw_user_stt_buf.append(ev["text"])
                            clean_in = sanitize_live_persian_transcript(ev["text"], is_input=True)
                            if not clean_in:
                                # اگر STT جمینی به خط هندی/آلمانی/لاتین نوشت، نمایش خام آن مسدود می‌شود
                                continue
                            ev["text"] = clean_in
                        user_transcript_buf.append(ev["text"])
                        await websocket.send_json(ev)
                        continue

                    if etype == "tool_call":
                        tool_call_pending = True
                        dropping_unsolicited_turn = False
                        await websocket.send_json(ev)
                        tool_resp = await execute_live_tool_calls(ev.get("calls") or [], uid)
                        await google_ws.send(_json.dumps(tool_resp))
                        continue

                    if etype in ("audio", "output_transcript", "text"):
                        # م9.7 — اگر پس از پایان نوبت اول، کاربر هنوز هیچ صحبتی نکرده باشد، از شروع نوبت تکراری ناخواسته (لوپ ۳ بار سلام) جلوگیری کن
                        if (
                            completed_model_turns > 0
                            and not user_spoke_since_last_turn
                            and not tool_call_pending
                            and not model_turn_active
                        ):
                            dropping_unsolicited_turn = True
                            continue
                        if dropping_unsolicited_turn:
                            continue
                        model_turn_active = True

                    if etype == "output_transcript" and ev.get("text"):
                        if is_persian_lock:
                            clean_out = sanitize_live_persian_transcript(ev["text"], is_input=False)
                            if not clean_out:
                                continue
                            ev["text"] = clean_out
                        model_transcript_buf.append(ev["text"])

                    # م9.5 / م9.7 — محاسبه زمان دقیق پخش صدای هوشیار روی اسپیکر گوشی و ارسال فریم باینری
                    if etype == "audio" and ev.get("data"):
                        pcm_raw = b""
                        try:
                            pcm_raw = _b64.b64decode(ev["data"])
                        except Exception:
                            pcm_raw = b""
                        if pcm_raw:
                            now_m = _time.monotonic()
                            dur_sec = len(pcm_raw) / 48000.0
                            server_speaker_busy_until = max(server_speaker_busy_until, now_m) + dur_sec
                            server_echo_guard_until = server_speaker_busy_until + 0.85
                            if use_binary_out and hasattr(websocket, "send_bytes"):
                                try:
                                    await websocket.send_bytes(pcm_raw)
                                    continue
                                except Exception:
                                    pass

                    # ارسال فوری رویداد صوتی/وضعیت به مرورگر پیش از هرگونه عملیات دیسک/دیتابیس
                    if etype == "turn_state" and ev.get("turn_complete") and dropping_unsolicited_turn:
                        dropping_unsolicited_turn = False
                        continue

                    await websocket.send_json(ev)

                    if etype == "turn_state" and ev.get("turn_complete"):
                        u_txt = " ".join(user_transcript_buf).strip()
                        raw_u_txt = " ".join(raw_user_stt_buf).strip()
                        m_txt = " ".join(model_transcript_buf).strip()
                        user_transcript_buf.clear()
                        raw_user_stt_buf.clear()
                        model_transcript_buf.clear()
                        if m_txt or model_turn_active:
                            model_turn_active = False
                            tool_call_pending = False
                            completed_model_turns += 1
                            user_spoke_since_last_turn = False
                            voiced_frames_since_last_turn = 0
                            server_echo_guard_until = max(server_speaker_busy_until, _time.monotonic()) + 0.85
                        # م9.7 — اگر STT جمینی کل جمله فارسی کاربر را با الفبای هندی/آلمانی نوشته بود، معادل دقیق فارسی را بازسازی و به زیرنویس ارسال کن
                        if is_persian_lock and raw_u_txt and not u_txt:
                            asyncio.create_task(
                                _restore_and_push_persian_user_transcript(raw_u_txt, m_txt)
                            )
                        elif u_txt:
                            try:
                                await _remember(uid, "user", f"[🎙 تماس زنده] {u_txt[:1000]}")
                            except Exception:
                                pass
                        if m_txt:
                            try:
                                await _remember(uid, "assistant", m_txt[:2000])
                            except Exception:
                                pass

        t1 = asyncio.create_task(_client_to_google())
        t2 = asyncio.create_task(_google_to_client())
        done, pending = await asyncio.wait([t1, t2], return_when=asyncio.FIRST_COMPLETED)
        for p in pending:
            p.cancel()
            try:
                await p
            except (asyncio.CancelledError, Exception):
                pass
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("live_voice_ws closed with error uid=%s err=%s", uid, e)
        try:
            await websocket.send_json({"type": "error", "message": "ارتباط صوتی زنده قطع شد."})
        except Exception:
            pass
    finally:
        if google_ws is not None:
            try:
                await google_ws.close()
            except Exception:
                pass
        elapsed = max(0, int(_time.monotonic() - started_at))
        if elapsed >= 3:
            try:
                await db.ai_live_inc_seconds(uid, today, elapsed)
            except Exception:
                logger.exception("ثبت زمان تماس صوتی زنده ناموفق بود uid=%s", uid)
        try:
            await websocket.close()
        except Exception:
            pass

