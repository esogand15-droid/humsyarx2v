# Audit Findings

Active register of confirmed findings. Updated during repair. Zero secret values are reproduced here.

## Critical — resolved

### F-001 — Live-looking secrets committed in `.env.example` and hardcoded fallback credentials in `telegram_downloader.py`
- **Locations**: `.env.example`, `backend/services/telegram_downloader.py:51-53,78-79`
- **Impact**: `.env.example` tracked live-looking `TELEGRAM_TOKEN`, `MONGODB_URI` with credentials, `ADMIN_ID`, `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`; `telegram_downloader.py` had hardcoded MTProto fallback app credentials.
- **Fix**: `.env.example` now contains non-secret placeholders only. Hardcoded MTProto fallback values were removed; `get_mtproto_downloader_client()` now raises a clear `RuntimeError` and requires operators to configure their own credentials.
- **Action required by owner**: rotate the previously committed Telegram bot token, MongoDB credentials, admin ID, and app credentials, and purge git history if the repository is/was public. Rotation cannot be performed from inside this repository.

### F-002 — Background DB bootstrap short-circuited on timeout (`backend/api/main.py`)
- **Impact**: first 8s `wait_for` attempt marked `_bootstrap_started=True`; background retry immediately returned, leaving indexes/migrations unfinished forever.
- **Fix**: replaced with one `asyncio.Task`, awaited via `asyncio.shield(...)`; timeout now lets the same task continue in the background without a duplicate launch.

### F-003 — Hardcoded default HMAC signing secret (`web_reader.py`, `pdf_renderer.py`)
- **Impact**: static source-code secret allowed token forgery for protected PDF pages, assets, and downloads.
- **Fix**: reader secret resolution now uses `READER_SIGNING_SECRET`, `SESSION_SECRET`, `TELEGRAM_TOKEN`, `BOT_TOKEN` in that order; no secret literal remains in source. If none is configured, an ephemeral per-process random key is used and a production warning is logged. `pdf_renderer.WatermarkStamper._secret()` now delegates to the same resolver.

## High — resolved

### F-004 — Broken dotted `__import__()` attribute lookups
- **Locations**: `backend/database/finance.py`, `backend/bot/bot.py`, `backend/bot/subscription.py`
- **Impact**: `AttributeError` in Zarinpal creation/cleanup jobs; silent subscription audit-log loss.
- **Fix**: replaced with direct `utc_now_iso` / `send_audit_log` references (both symbols were already imported in those modules).

### F-005 — MongoDB TTL fields stored as ISO strings
- **Locations**: `backend/services/image_jobs.py` (`ai_image_jobs.created_at`), `backend/api/routers/web_ink.py` (`web_ink_sync_log.created_at`)
- **Impact**: MongoDB TTL monitor ignores string values; records never expired.
- **Fix**: both writes now use `now_utc()` BSON datetimes. The `web_ink_sync_log` uses `_id = "<uid>:<mutation_id>"`, so per-user isolation is preserved in the primary key.
- **Residual risk**: the old global unique index on `web_ink_sync_log.mutation_id` (created in `backend/database/core.py:251`) remains; changing it needs an explicit index migration and was not applied in this pass to avoid destructive schema changes.

### F-006 — Missing `await` on shared HTTP client & unescaped Telegram HTML
- **Locations**: `backend/api/telegram_send.py`, `backend/bot/start.py`
- **Fix**: `_send()` awaits `get_shared_client(...)`; user-controlled file names, descriptions, and registration names are escaped with `html.escape` before being inserted into HTML-formatted Telegram messages.

### F-007 — Null dereference for RBAC-only `grade_rep`
- **Location**: `backend/bot/admin.py:160`
- **Fix**: `(role_doc or {}).get(...) or await db.get_scoped_intake(uid)`.

### F-008 — Test suite contamination from top-level `load_dotenv()`
- **Location**: `backend/bot/bot.py:22-24`
- **Fix**: `load_dotenv()` is skipped when running under pytest or when `HUMSYAR_SKIP_DOTENV=1`, preventing workspace `.env` keys from leaking into `VaultCrudTests`. `VaultCrudTests` failures disappeared in post-fix targeted runs.

### F-009 — LocalStorageDriver concurrency / eviction race
- **Location**: `backend/services/storage.py`
- **Impact**: adversarial stress test produced `WinError 5` on Windows when an atomic replacement hit an open cached page; immediate eviction also caused read thrashing (`successful_reads` 10–20 vs required >50).
- **Fix**: readers register under `_read_lock` before existence checks; cache writes hold the same lock with a bounded retry for Windows `os.replace()`; `evict_lru_cache()` skips pages written in the last 0.5s, while explicit cache-size enforcement via `check_and_evict_cache()` passes `skip_fresh=False`. Both the adversarial concurrency case and the low-threshold eviction case pass.

## Medium — resolved / partially resolved

### F-010 — Uncalled v6 DB migration
- **Location**: `backend/database/migrations.py`
- **Fix**: `run_migrations()` now calls `_migrate_v6_rank_presentation(db)` for `cur < 6`.

### F-011 — Incomplete blacklist check in API auth branches
- **Location**: `backend/api/auth.py`
- **Fix**: wa_session and x_init_data branches now reject `blacklisted` users like the other branches.

### F-012 — Frontend `ds:ratchet` regression & malformed Python line
- **Fix**: removed 5 redundant `!important` declarations in `apps/student/src/design/ui.css`; ratchet now reports `important 83/83 ok`. Fixed malformed one-line `if` body in `backend/api/main.py`.

### F-013 — CI / deployment configuration bugs
- **Fix**: CI now installs requirements, compiles `backend/`, and runs `tests/run_ci.py`; matrix includes `apps/student`; Railway `watchPatterns` includes `backend/**`, `core/**`, `payments/**`, `ring/**`; nginx static root no longer points to retired `miniapp/public`.

## Previously observed, not fully remediated in this pass
- Hardcoded DB name `"medicalbot"` in ~45 call sites (`backend/api/...`, `backend/bot/...`, `backend/database/...`).
- `S3StorageDriver` is a stub that writes locally even when configured for S3; `LocalStorageDriver.get_stats()/evict_lru_cache()` still do synchronous filesystem scans on the async loop.
- N+1 DB queries in several resource/reference/admin endpoints.
- Several lower-severity findings from the service/bot/database sub-audits were interrupted by subagent quota errors; their partial transcripts remain under their conversation log directories and were not treated as verified findings.
