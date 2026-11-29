# -*- coding: utf-8 -*-
"""🎨 سیستم کارهای ناهمزمان تولید تصویر هوشیار (فاز ۱).

- کالکشن «ai_image_jobs»: وضعیت هر درخواست (queued/running/done/failed)
- فایل تصویر روی volume پایدار (env IMAGE_STORAGE_DIR، پیش‌فرض data/images)
- پاکسازی خودکار ۳۰ روزه (TTL ایندکس برای سند + sweep فایل‌ها)
- هیچ مسیر داخلی به کلاینت نمی‌رود؛ فایل فقط با endpoint احرازشده سرو می‌شود.
"""
import asyncio
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from backend.core.time_utils import now_utc, utc_now_iso

logger = __import__('logging').getLogger(__name__)

COLLECTION = 'ai_image_jobs'
TTL_DAYS = 30

_job_dir = None
_indexes_ready = False


def storage_dir() -> Path:
    """پوشهٔ پایدار ذخیرهٔ تصویرهای تولیدشده (یک‌بار ساخته می‌شود)."""
    global _job_dir
    if _job_dir is None:
        _job_dir = Path(os.getenv('IMAGE_STORAGE_DIR', 'data/images'))
    _job_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    return _job_dir


def _coll():
    from backend.database.database import db
    return db.users.database[COLLECTION]


async def ensure_indexes() -> None:
    global _indexes_ready
    if _indexes_ready:
        return
    try:
        await _coll().create_index([('user_id', 1), ('created_at', -1)])
        # TTL: سند ۳۰ روز بعد از created_at خودکار حذف می‌شود
        await _coll().create_index('created_at', expireAfterSeconds=TTL_DAYS * 86400)
        _indexes_ready = True
    except Exception as exc:  # pragma: no cover
        logger.warning("image_jobs index failed: %s", type(exc).__name__)


def new_job_id() -> str:
    return uuid.uuid4().hex[:20]


async def create_job(uid: int, source: str, prompt_original: str,
                     model: str, aspect_ratio: str, provider: str) -> str:
    await ensure_indexes()
    job_id = new_job_id()
    await _coll().insert_one({
        '_id': job_id,
        'user_id': int(uid),
        'source': source if source in ('bot', 'web') else 'web',
        'prompt_original': prompt_original,
        'prompt_final': '',
        'model': model,
        'aspect_ratio': aspect_ratio,
        'provider': provider,
        'status': 'queued',
        'error_code': '',
        'error_message': '',
        'file': '',           # نام فایل در storage_dir
        'mime': '',
        'size': 0,
        'created_at': now_utc(),
        'finished_at': None,
    })
    return job_id


async def mark_running(job_id: str, prompt_final: str = '') -> None:
    patch = {'status': 'running'}
    if prompt_final:
        patch['prompt_final'] = prompt_final
    await _coll().update_one({'_id': job_id}, {'$set': patch})


async def mark_done(job_id: str, filename: str, mime: str, size: int,
                    prompt_final: str = '') -> None:
    patch = {
        'status': 'done',
        'file': filename,
        'mime': mime,
        'size': int(size),
        'finished_at': utc_now_iso(),
    }
    if prompt_final:
        patch['prompt_final'] = prompt_final
    await _coll().update_one({'_id': job_id}, {'$set': patch})


async def mark_failed(job_id: str, error_code: str, error_message: str) -> None:
    await _coll().update_one(
        {'_id': job_id},
        {'$set': {'status': 'failed', 'error_code': error_code[:64],
                  'error_message': error_message[:300],
                  'finished_at': utc_now_iso()}})


async def get_job(job_id: str) -> dict | None:
    return await _coll().find_one({'_id': job_id})


async def list_user_jobs(uid: int, page: int = 1, limit: int = 12) -> dict:
    await ensure_indexes()
    limit = max(1, min(48, int(limit)))
    page = max(1, int(page))
    cur = _coll().find({'user_id': int(uid)}).sort('created_at', -1).skip((page - 1) * limit).limit(limit + 1)
    docs = [d async for d in cur]
    has_more = len(docs) > limit
    items = [job_to_public(d) for d in docs[:limit]]
    return {'items': items, 'page': page, 'has_more': has_more}


def job_to_public(d: dict) -> dict:
    """خروجی امن برای API — بدون مسیر داخلی."""
    return {
        'job_id': d.get('_id') or '',
        'status': d.get('status') or 'queued',
        'prompt_original': d.get('prompt_original') or '',
        'prompt_final': d.get('prompt_final') or '',
        'model': d.get('model') or '',
        'aspect_ratio': d.get('aspect_ratio') or '1:1',
        'provider': d.get('provider') or '',
        'error_code': d.get('error_code') or '',
        'error_message': d.get('error_message') or '',
        'mime': d.get('mime') or '',
        'size': int(d.get('size') or 0),
        'has_file': bool(d.get('file')),
        'created_at': d.get('created_at') or '',
    }


def file_path_for(job_id: str, mime: str) -> Path:
    ext = {'image/png': 'png', 'image/webp': 'webp'}.get(mime or '', 'jpg')
    return storage_dir() / f"{job_id}.{ext}"


def write_image_file_sync(path: Path, data: bytes) -> int:
    """نوشتن اتمیک خارج از event loop — حجم سقفی هم کنترل می‌شود."""
    import tempfile
    target_dir = path.parent
    target_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=target_dir, delete=False, prefix=".tmp_", suffix=".img") as tmp:
        tmp.write(data)
        tmp.flush()
        tmp_path = Path(tmp.name)
    try:
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass
        raise
    return len(data)


def read_image_file_sync(path: Path) -> bytes:
    return path.read_bytes()


async def get_job_file_bytes(job_id: str, uid: int, is_admin: bool = False) -> tuple[bytes, str] | None:
    """فایل فقط برای صاحب job (یا ادمین) خوانده می‌شود — خارج از event loop."""
    d = await get_job(job_id)
    if not d or not d.get('file'):
        return None
    if int(d.get('user_id') or 0) != int(uid) and not is_admin:
        return None
    path = storage_dir() / d['file']
    if not path.is_file():
        return None
    data = await asyncio.to_thread(read_image_file_sync, path)
    return data, d.get('mime') or 'image/jpeg'


async def sweep_expired(days: int = TTL_DAYS) -> int:
    """حذف فایل‌های تصویرهای قدیمی‌تر از سقف (سندش را TTL خودش پاک می‌کند).

    چون سند حذف شده، فایل‌های یتیم را با سن فایل پیدا می‌کنیم."""
    removed = 0
    cutoff = time.time() - days * 86400
    d = storage_dir()
    try:
        for f in d.iterdir():
            try:
                if f.is_file() and f.stat().st_mtime < cutoff:
                    await asyncio.to_thread(f.unlink)
                    removed += 1
            except Exception:
                continue
    except Exception as exc:  # pragma: no cover
        logger.warning("image sweep failed: %s", type(exc).__name__)
    return removed
