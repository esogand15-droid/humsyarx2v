# Telegram Cloud Media Architecture — HumsYarX

**Status:** Stage A read-only investigation, updated with Stage C implementation evidence. No application source, production data, or deployment was modified by this agent.
**Scope:** Video, professor voice/audio, and PDF delivery through Telegram Bot API / MTProto / FastAPI proxy into the miniapp and web student app.
**Evidence convention:** `path:line` references are from the working tree at `d:\humsyarx project`. No bot token, API hash, or credential-bearing URL is reproduced.
**Regeneration note:** This is the authoritative replacement for the placeholder that appeared during the restoration phase. It was regenerated from board evidence (#181, #198, #206–#213, #218–#221, #235, #281) and a fresh read-only check of the Stage C source on 2026-11-29.

---

## 1. Executive model

Telegram is the canonical blob store for user-visible course files. MongoDB stores a `file_id` pointer plus presentation metadata; it does **not** store the media bytes. The web stack never sends a Telegram token or `api.telegram.org/file/bot...` URL to the browser. Instead it issues short-lived HMAC-signed URLs on the application's own origin and proxies bytes server-side, forwarding browser `Range` requests for seekable playback.

There are three media delivery lanes:

| Lane | Client | Wire path | Typical files |
|---|---|---|---|
| Bot push | Telegram chat | Bot API `sendVideo` / `sendVoice` / `sendDocument` using `file_id` | User clicks download in bot / miniapp |
| Signed proxy | Browser `<video>`, `<audio>`, `<img>` | `GET /api/resources/preview/...` or `/api/references/preview/...` with `uid`, `exp`, `token` | In-app video/voice/PDF preview |
| Server-rendered reader | Browser WebP pages | Signed manifest → signed page/thumbnail URLs → PyMuPDF render + watermark | Protected PDF handouts |

Underneath the signed proxy there is a three-tier downloader:

1. **Tier 1 — local Telegram Bot API** (`TELEGRAM_LOCAL_API_URL`), allowing direct filesystem copy or local HTTP file fetch.
2. **Tier 2 — cloud Bot API** via `bot.get_file()` / `getFile` and HTTPS file fetch; hard 20 MB ceiling on the cloud API.
3. **Tier 3 — MTProto** via a singleton Kurigram/Pyrogram client for `>20 MB`, unknown size, or cloud failure. It supports streamed ranges and a disk cache.

---

## 2. Identity and metadata: what is actually stored

### 2.1 Telegram-side identifiers

| Identifier | Where it appears | Persistence status |
|---|---|---|
| `file_id` | Incoming PTB `File` objects (`backend/bot/resources.py:135-151`, `backend/services/lecture_scribe.py:573-584`); returned by Bot API uploads (`backend/api/telegram_send.py:78-87`). | **Stored** in `bs_content.file_id` (`backend/database/content.py:354-369`) and `ref_files.file_id` (`backend/api/routers/content_admin.py:1471-1488`). This is the operational pointer for send/getFile/stream. |
| `file_unique_id` | Captured in ephemeral lecture-scribe sessions (`backend/services/lecture_scribe.py:578`); stored for q-bank image records (`backend/database/ai_quiz.py:32-45`). | **Not stored for course video/voice/PDF records.** A rotated/expired `file_id` has no stable secondary identity in main collections. |
| `chat_id`, `message_id` | Captured in ephemeral lecture-scribe file info (`backend/services/lecture_scribe.py:581-582`), passed to downloader (`backend/services/lecture_scribe.py:1036-1043,1073-1080`). Temporary upload messages are deleted (`backend/api/telegram_send.py:80-86`). | **Not persisted on `bs_content` / `ref_files`.** Without them, MTProto Tier 3 can only use strategy 3B (`download_media(message=file_id)`), not the fresher message-context strategy 3A. |
| `file_size` | From Telegram upload objects (`backend/services/lecture_scribe.py:542-544,572`) or admin upload length (`backend/api/routers/content_admin.py:1098-1118,1471-1488`). | Stored and used for the `>20 MB` routing decision. Legacy migration sets `file_size=0` (`backend/database/content.py:601-655`). |
| `mime_type`, `file_extension` | Derived from PTB objects (`backend/services/lecture_scribe.py:492-538`) or multipart content type (`backend/api/routers/content_admin.py:1117,1487`). | Stored; used for previewability, canonical MIME, display names, and format sniffing. |
| display metadata | `original_file_name`, `display_file_name`, `display_name`, `branding_enabled` | Stored and sanitized/de-duplicated (`backend/database/content.py:293-370`). Telegram's physical filename changes only after a real re-upload (`backend/api/routers/content_admin.py:1179-1200`, `backend/services/telegram_file_rename_service.py:210-235`). |

**Naming caveat:** the `id` returned by `GET /api/resources/files/{session_id}` and `/api/references/files/{book_id}` is the Mongo `_id`, not the Telegram `file_id` (`backend/api/routers/resources.py:70-105`, `references.py:51-87`). Many handlers call the Mongo id `file_id`; the Telegram id is read from the record after lookup (`resources.py:563-577`, `references.py:561-575`).

### 2.2 Ingestion paths

1. **Web admin upload** — `POST /api/content/session-content` and `/api/content/references/files` read at most 45 MB (`MAX_UPLOAD_BYTES = 45 * 1024 * 1024`, `backend/api/routers/content_admin.py:29,1098,1471`), validate magic bytes, upload raw bytes to the admin chat via `sendDocument` (`backend/api/telegram_send.py:26-87`), delete the temp message, and persist the returned `file_id` plus metadata.
2. **Bot upload** — `backend/bot/resources.py:128-176` captures `file_id` from document/video/audio/voice and stores it through legacy `db.add_resource` / `db.add_video` paths (`backend/bot/resources.py:197-204,236`).
3. **Lecture scribe** — stores `tg_file_id`, `file_unique_id`, `file_size`, `chat_id`, `message_id` in a short-lived session (`backend/services/lecture_scribe.py:573-585`), then streams to disk with `download_telegram_media` for Gemini processing (`backend/services/lecture_scribe.py:1019-1084`). These identifiers are not reused as content pointers.

---

## 3. Bot API getFile workflow and URL construction

### 3.1 Cloud Bot API

- Token from `TELEGRAM_TOKEN` or `BOT_TOKEN`; `API_BASE = https://api.telegram.org/bot<token>` built at import (`backend/api/telegram_send.py:12-13`).
- **Stage C update:** the cache now stores only the raw `file_path` for 300 seconds (`_FILE_PATH_CACHE`, `telegram_file_path()`, `backend/api/telegram_send.py:107-145`). `_FILE_URL_CACHE` is a backward-compatible alias holding the same path-only values. `telegram_file_url()` rebuilds the credential-bearing URL just in time (`backend/api/telegram_send.py:148-153`). This removes long-lived token URLs from process memory; the original architecture cached the full URL (`backend/api/telegram_send.py:106-141` before Stage C).
- Download URL shape (constructed, never logged): `https://api.telegram.org/file/bot<token>/<file_path>`.
- `proxy_telegram_preview()` forwards only the browser's `Range` header to Telegram, streams 256 KiB chunks, copies `Content-Length` / `Content-Range`, sets `Accept-Ranges`, `Content-Disposition`, `Cache-Control: private, max-age=3600`, and maps pre-header upstream failures to HTTP 502 (`backend/api/telegram_send.py:199-269`).
- **Stage C update:** mid-stream `httpx.HTTPError`/unexpected exceptions are logged by exception class only, the upstream/client are closed in `finally`, and `CancelledError` is re-raised (`backend/api/telegram_send.py:247-260`). No trailers were added; the post-header status cannot be changed.
- `download_telegram_file()` buffers the whole response with a hard 2000 MB cap (`backend/api/telegram_send.py:269-299`); `download_telegram_file_any_size()` falls back to MTProto (`backend/api/telegram_send.py:302-308`).
- Browser never sees a Telegram URL or token.

### 3.2 Local Bot API

- Optional `TELEGRAM_LOCAL_API_URL` selects a local Bot API server. `infrastructure/docker/docker-compose.telegram-api.yml:1-15` exposes `127.0.0.1:8081`, provides `TELEGRAM_API_ID/HASH`, sets `TELEGRAM_LOCAL=true`, and mounts a data volume.
- Tier 1 calls `<local>/bot<token>/getFile`, then either copies `file_path` directly from local disk or streams `<local>/file/bot<token>/<file_path>` (`backend/services/telegram_downloader.py:133-176`).
- Dedicated rename pipeline prefers local API, falls back to cloud then MTProto (`backend/services/telegram_file_rename_service.py:17-37,210-235`); it buffers whole files up to 2 GB (`:57-87`).
- **No local Bot API server is started by `infrastructure/docker/docker-compose.vps.yml`** (services: app, mongo, render_worker, caddy). It must be deployed separately. If `TELEGRAM_LOCAL_API_URL` is set while the container is absent, Tier 1 fails and falls through silently (`telegram_downloader.py:281-290`).

### 3.3 MTProto

- `get_telegram_credentials()` requires `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, and a bot token; embedded fallback credentials were removed (`backend/services/telegram_downloader.py:33-60`, `AUDIT_FINDINGS.md` F-001).
- Singleton Kurigram `Client`: `in_memory=True`, `no_updates=True`, `max_concurrent_transmissions=4`, `workdir=tempfile.gettempdir()` (`backend/services/telegram_downloader.py:63-110`).
- Tier selection (`backend/services/telegram_downloader.py:244-306`): Tier 1 when local URL configured; Tier 2 only for `0 < file_size <= 20 MiB`; Tier 3 for larger/unknown size or Tier 2 failure. Tier 3A uses `get_messages(chat_id, message_id)` then `download_media(message=msg)` for a fresh `file_reference`; Tier 3B falls back to `download_media(message=file_id)`.
- **Stage C update:** FastAPI lifespan now calls `stop_mtproto_downloader_client()` on shutdown (`backend/api/main.py:173-174`), complementing the bot shutdown (`backend/bot/bot.py:2959-2997`). `MEDIA_MTPROTO_WARMUP` remains `0` (`backend/api/main.py:89`); do not re-enable without memory sizing because a previous warmup caused SIGKILL/code 137.

---

## 4. Exact data-flow stages

### 4.1 Browser video / professor voice preview

1. Client requests `GET /api/resources/preview-url/{content_id}` or `/api/references/preview-url/{file_id}` with an authenticated session (`backend/api/routers/resources.py:503-523`; `references.py:508-528`).
2. Server loads the Mongo item, enforces intake scope and previewable MIME/extension, signs `uid:scope:record_id:exp` with an HMAC derived from the bot token (`backend/api/telegram_send.py:156-196`), and returns a same-origin relative URL. `PREVIEW_TTL_SEC` defaults to 21600s (`backend/api/telegram_send.py:172-181`).
3. Browser assigns that URL to a shared `<video>`/`<audio>` element (`apps/student/src/lib/mediaHost.ts:14-48`; `apps/student/src/screens/reader/MediaView.tsx:353-658`). No Telegram URL/token reaches the client.
4. Browser sends `GET /api/.../preview/{id}?uid&exp&token` with `Range: bytes=N-`.
5. `_preview_user()` verifies HMAC and reloads the user from MongoDB; resource access is re-checked (`resources.py:475-500`, `references.py:485-505`).
6. Per-user rate limit: 300/hour for initial requests; continuation ranges (`Range` start > 0) are not counted (`resources.py:537-545`; `references.py:538-542`; `media_stream.py:107-117`).
7. Handler re-loads item, re-checks intake/fork, reads `file_id`, `file_size`, `mime_type`, `file_extension`, calls `proxy_telegram_preview()` (`resources.py:546-577`; `references.py:544-575`).
8. Proxy routing (`backend/api/telegram_send.py:199-245`): disk cache hit → `FileResponse`; `size > 20 MiB` and MTProto enabled → `mtproto_response()`; else `telegram_file_path()` → JIT URL → streamed fetch with Range pass-through; cloud failure + MTProto enabled → MTProto fallback; else 502.
9. MTProto response (`backend/services/media_stream.py:370-409`): parses first range, emits exact `Content-Length` / `Content-Range`, 206/416, slices 1 MiB chunks with 20s per-chunk deadline and 3 retries (`media_stream.py:29-33,325-367`). Background full download warms the disk cache when the file is at most one quarter of the cache cap.
10. Full cache fills use atomic `.part` → `os.replace`, optional one-shot ffmpeg `faststart` MP4 remux, then LRU eviction (`media_stream.py:201-268`). Cache key is `sha256(file_id)[:40]`, so `file_id` rotation creates a new entry.

### 4.2 Protected PDF reader

1. `GET /api/web/library/view-url/{scope}/{id}` resolves scope/fork and calls the corresponding `preview_url()` for PDF/video/audio/image kinds (`backend/api/routers/web_reader.py:194-273`).
2. `GET /api/web/reader/manifest/{scope}/{file_id}` enforces feature access and loads the item; on storage miss it calls `_fetch_and_cache_master_pdf()` (`backend/api/routers/web_reader.py:610-683`).
3. `_fetch_and_cache_master_pdf()` checks in-memory bytes, local path, then Telegram `file_id` via `download_telegram_file_any_size()`, and saves the original to `LocalStorageDriver` under `$STORAGE_ROOT/originals/<safe_id>.pdf` (`backend/api/routers/web_reader.py:427-459`; `backend/services/storage.py:22,105-155,193-213`).
4. `PdfRenderer.get_document_manifest()` computes page count/dimensions; cached in `_MANIFEST_DIM_CACHE` (256 entries) (`backend/api/routers/web_reader.py:462,648-683`; `backend/services/pdf_renderer.py:104-142`).
5. Page URLs are signed with `uid:file_id:page:exp`; `READER_URL_TTL_SEC` defaults to 10800s (5m–24h clamp) (`backend/api/routers/web_reader.py:80-94,413-424,672-683`).
6. `GET /api/web/reader/page/{file_id}/{page}` resolves student, checks expiry and HMAC, rasterizes 150 DPI WebP on cache miss with singleflight, burns in a forensic watermark, returns `Cache-Control: no-store` (`backend/api/routers/web_reader.py:492-570,686-735`; `backend/services/pdf_renderer.py:171-315`).
7. Thumbnails use the same cache with virtual slot `1_000_000 + page` (`backend/api/routers/web_reader.py:573-607,738-802`).

### 4.3 Bot delivery (download button)

1. Mini App `POST /api/resources/download/{content_id}` or `/api/references/download/{file_id}` enforces access, resolves forks, checks stored `file_id`, and guards duplicate sends per user (`backend/api/routers/resources.py:336-472`; `references.py:343-481`).
2. `send_bs_content()` / `send_ref_file()` call `sendVideo` for `type == video`, `sendVoice` for `voice`, else `sendDocument`, reusing stored `file_id` (`backend/api/telegram_send.py:348-377,380-412`). No token/URL returned to client.

---

## 5. Mermaid architecture diagram

```mermaid
flowchart TD
    Admin["Web admin / Telegram admin upload"] -->|"multipart <=45MB"| Upload["backend/api/routers/content_admin.py<br/>upload_and_get_file_id"]
    Upload -->|"sendDocument"| TGBot["Telegram Cloud Bot API"]
    TGBot -->|"result.document.file_id"| DB[("MongoDB<br/>bs_content / ref_files<br/>file_id + mime + size + display name")]
    BotIngest["Lecture scribe / bot upload"] -->|"file_id, unique_id, chat_id, msg_id"| DB
    BotIngest -->|"download_telegram_media"| JobDisk[("Job temp disk")]

    Student["Student browser / Mini App"] -->|"signed preview-url"| API["FastAPI preview endpoints<br/>resources / references"]
    API -->|"HMAC uid:scope:id:exp"| Student
    Student -->|"GET preview + Range"| Proxy["proxy_telegram_preview<br/>Stage C: file_path cache + JIT URL"]
    Proxy --> Cache{"Disk cache hit?"}
    Cache -->|"yes"| FileResp["FileResponse 206 / 416"]
    Cache -->|"no, size >20MB"| MT["MTProto stream_media<br/>Range + 1MB chunks + retry"]
    Cache -->|"no, size <=20MB"| GF["getFile -> file_path -> JIT URL -> HTTP Range proxy"]
    GF -->|"file too big / failure"| MT
    MT -->|"background full download"| DiskCache[("MEDIA_CACHE_DIR<br/>sha256(file_id).bin")]
    DiskCache --> Cache
    TGBot --> GF
    TGBot --> MT

    Student -->|"PDF view-url"| Reader["web_reader manifest"]
    Reader --> Storage[("LocalStorageDriver<br/>originals + cache_webp")]
    Reader -->|"storage miss"| PDFFetch["download_telegram_file_any_size"]
    PDFFetch --> GF
    PDFFetch --> MT
    Reader --> Pages["signed WebP pages<br/>PyMuPDF + watermark"]

    Student -->|"download button"| Send["sendVideo / sendVoice / sendDocument(file_id)"]
    Send --> TGBot
```

---

## 6. Constraints, caching, rate limits, and token handling

| Topic | Actual behavior | Evidence |
|---|---|---|
| Cloud `getFile` limit | 20 MiB; tier gate in downloader and proxy | `telegram_downloader.py:292-297`; `media_stream.py:29`; `telegram_send.py:221` |
| Admin upload cap | 45 MiB app layer; Caddy request body cap 50 MB; nginx 100M | `content_admin.py:29`; `infrastructure/proxy/Caddyfile:16-19`; `infrastructure/deployment/nginx-humsyar.conf:26` |
| Downloader doc ceiling | Docstring claims up to 2 GB; enforced cap only in in-memory helpers | `telegram_downloader.py:6,211`; `telegram_send.py:280`; `telegram_file_rename_service.py:78` |
| Preview token TTL | 21600s default, min 300s via `PREVIEW_TOKEN_TTL_SEC` | `telegram_send.py:172-181`; `tests/test_media_stream.py:235-236` |
| Reader page TTL | 10800s default, clamp 300–86400 | `web_reader.py:80-94` |
| file_path cache | **Stage C:** 300s, in-process, max 2000 entries, stores raw `file_path` only; JIT URL rebuild | `telegram_send.py:107-153` |
| Media disk cache | 10 GB default, LRU by mtime, keyed by `sha256(file_id)` | `media_stream.py:122-187,242-268` |
| PDF WebP cache | 4.5 GB high / 3.5 GB low watermark, on disk | `backend/services/storage.py:25-27,337-350` |
| Rate limits | 300/hour per user initial preview; ref download 60/min; global 120/min; continuation ranges excluded; in-memory per-process | `resources.py:541-545`; `references.py:355,541-542`; `rate_limit.py:31-36,129-135`; `main.py:1150-1164` |
| HTTP timeouts | getFile 10/20s, proxy read 300s, Tier 1 read 600s, MTProto chunk 20s | `telegram_send.py:125-126,232`; `telegram_downloader.py:142,162`; `media_stream.py:32` |
| Retries | MTProto stream: 3 chunk resumes with backoff; Tier 2 → Tier 3; cloud failure → MTProto; no retry for getFile HTTP errors | `media_stream.py:33,354-360`; `telegram_downloader.py:194-201,292-305`; `telegram_send.py:224-230` |
| Token handling | Token only in server env; HMAC derived from token for preview; reader secret chain `READER_SIGNING_SECRET→SESSION_SECRET→TELEGRAM_TOKEN→BOT_TOKEN`; Stage C removes token URL from cache; logs use error-class only | `telegram_send.py:12-13,107-196,247-260`; `web_reader.py:385-410`; `telegram_downloader.py:145,174,233`; `AUDIT_FINDINGS.md` |
| Proxy buffering | Caddy `flush_interval -1`, keepalive; Python GZip skips Range/preview; Range header bound to 16 intervals / 512 chars | `infrastructure/proxy/Caddyfile:62-75`; `backend/api/main.py:200-238,404-462` |
| Persistent media cache volume | None in either deployment path; cache defaults to `/data/storage/media_cache`, 10 GB cap; Compose declares only Mongo volume | `media_stream.py:122-134`; `Dockerfile:109-117`; `infrastructure/docker/docker-compose.vps.yml:49-50` |
| Edge compression/body | Caddy `encode zstd gzip` globally (no Range exclusion) and 50MB body cap; nginx Range forwarding lacks `proxy_force_ranges on` | `infrastructure/proxy/Caddyfile:14,16-19`; `infrastructure/deployment/nginx-humsyar.conf:80-94`; `backend/api/main.py:404-462` |
| Rate-limit IP source | Raw first `X-Forwarded-For` trusted; rotateable if edge does not overwrite | `rate_limit.py:38-50`; `backend/api/main.py:1150-1164` |

> [!IMPORTANT]
> Cross-agent deploy evidence (@infra-net #198, @sec-config #212): the VPS compose mounts `./Caddyfile` while the checked-in file is `infrastructure/proxy/Caddyfile`, so that stack cannot start as written. The live edge path remains ambiguous. Real playback and Telegram reachability are **not verified**.

---

## 7. Suspected failure points (ranked by likelihood/impact)

### P0 — MTProto lifecycle and cold start

- FastAPI defaults `MEDIA_MTPROTO_WARMUP=0` (`backend/api/main.py:89`) after a code-137 OOM; first `>20 MB` request constructs the client inline (`media_stream.py:196-198`, `telegram_downloader.py:63-110`), adding login/handshake latency to the user's first play.
- **Stage C mitigation:** FastAPI shutdown now stops the singleton (`backend/api/main.py:173-174`); no warmup revert. The 1.2 CPU / 3 GB app container (`docker-compose.vps.yml:29-36`) remains a tight envelope for PTB + Pyrogram + PDF rendering.

### P1 — Missing `chat_id` / `message_id` on content records

- MTProto 3A message-context refresh needs the original message (`telegram_downloader.py:214-230`), but course/ref records do not persist these values (`content.py:354-369`; `content_admin.py:1114-1119,1484-1488`). Only ephemeral lecture sessions retain them (`lecture_scribe.py:573-584`).
- Consequence: long-lived files can fail via Tier 3B after `file_id` rotation/reupload. `file_unique_id` is a stable identity but is not stored for these records.

### P1 — 20 MB routing depends on trusted `file_size`

- Proxy routes by recorded `file_size` (`telegram_send.py:216,221`). Legacy records with `file_size=0` (`content.py:601-655`) bypass the size gate; cloud getFile fails and MTProto fallback is used only if enabled, otherwise 502 (`telegram_send.py:224-230`). If MTProto credentials are missing, large media cannot play.

### P1 — Signed URL expiry and secret consistency

- Preview tokens last 6h (`telegram_send.py:172-181`) and reader pages 3h (`web_reader.py:80-94`). Frontend refreshes ~120s early (frontend-media #193). Clock skew or multiple workers with no explicit `READER_SIGNING_SECRET` derive different ephemeral keys (`web_reader.py:385-410`) and invalidate links/tokens. env templates do not set the dedicated secret.

### P1 — Local API configured but not deployed on documented VPS path

- `docker-compose.telegram-api.yml` exists but is not included in `docker-compose.vps.yml`. A stale `TELEGRAM_LOCAL_API_URL` causes silent Tier 1 failure and fallthrough (`telegram_downloader.py:281-290`).

### P2 — Media cache has no persistent volume

- `/data/storage/media_cache` with 10 GB cap (`media_stream.py:122-134`); Dockerfiles claim no persistent data, compose declares only Mongo volume. Restarts lose cache; if `/data` is unwritable for uid 10001, background full downloads fail and previews stay cold.

### P2 — Edge proxy can alter Range/compression

- Caddy compresses globally (`Caddyfile:14`) while Python skips gzip on Range/preview (`backend/api/main.py:404-462`). A compressed/strip-`Content-Length` 206 breaks seek. nginx may send empty `Range` and lacks `proxy_force_ranges on` (`nginx-humsyar.conf:80-94`). The checked-in VPS Caddy mount is broken.

### P2 — Signed reader URLs without fresh entitlement recheck

- Page/asset/download endpoints accept signed uid-only URLs without re-running subscription/intake guards (`web_reader.py:686-735,952-1010`), unlike preview endpoints (`resources.py:475-577`; `references.py:485-575`). A leaked link stays valid until expiry.

### P2 — Rate-limit bypass via forwarded IP

- `_client_key()` trusts raw first `X-Forwarded-For` (`rate_limit.py:38-50`); clients can rotate it unless the edge overwrites it (`Caddyfile:63-68` sets `{remote_host}`).

### P2 — Stream truncation after headers

- `_iter_range()` returns when retries end (`media_stream.py:354-360`) with full `Content-Length` already sent; player may buffer indefinitely. Stage C closes cloud proxy streams cleanly and logs error classes (`telegram_send.py:247-260`) but cannot change post-header status; no trailers were added.

### P2 — Full-file buffering / memory pressure

- `download_telegram_file()` (`telegram_send.py:269-299`), `download_for_rename()` (`telegram_file_rename_service.py:57-87`), and PDF reader storage writes (`web_reader.py:427-459,823-866`) buffer whole files under a 3 GB app cap.

### P3 — Secret hygiene

- Stage C removed credential URLs from the process cache. @sec-config reported secret-shaped values in `docs/DEPLOYMENT_GUIDE.md:45-54` (values withheld); coordinator assigned documentation-only sanitization to @sync-github (#219). Token fallback for reader signing means token rotation invalidates outstanding signed URLs.

### P3 — `file_id` rotation on rename

- Web/bot rename re-uploads and swaps `file_id` (`content_admin.py:1179-1200`; `telegram_file_rename_service.py:210-235`), changing cache key and invalidating old links; without persisted chat/message IDs, MTProto 3A cannot be used afterwards.

---

## 8. Stage C changes and verification (post-investigation, no edits by this agent)

Per @backend-media (#221) and `MEDIA_FIX_CHANGELOG.md`:

- **MEDIA-1** FastAPI lifespan shutdown for the MTProto singleton (`backend/api/main.py:173-174`), warmup default unchanged.
- **MEDIA-2** `_FILE_PATH_CACHE` / `telegram_file_path()` stores only `file_path`; `telegram_file_url()` rebuilds the URL just in time; `_FILE_URL_CACHE` alias kept for importers (`backend/api/telegram_send.py:107-153`).
- **MEDIA-3** Cloud proxy stream closes cleanly with error-class-only logs, no trailers, Range headers untouched (`backend/api/telegram_send.py:247-260`).
- Focused tests: `tests/test_media_lifecycle_and_cache_safety.py` asserts no token in cache, lifespan shutdown, and safe error logging.
- Verification reported by @backend-media: `python -m pytest -q tests/test_media_lifecycle_and_cache_safety.py tests/test_media_stream.py tests/test_telegram_downloader.py` → **33 passed, 1 warning** (system Python, exit 0).
- Full-repo re-gate by @media-qa (#281): `python -m pytest -q --ignore=tests/test_dev_servers_empirical_challenge.py` → **1960 passed, 156 skipped, 5 warnings, 391 subtests passed**, exit 0; frontend builds exit 0; compileall exit 0. Real playback remains BLOCKED (no live app/credentials).

---

## 9. Recommendations (not applied by this agent)

1. Keep the minimal Stage C fix set; do not re-enable warmup without memory measurement.
2. Persist `file_unique_id`, `chat_id`, `message_id`, and authoritative `file_size` on content/ref records via a reversible migration **only if coordinator authorizes** (db-metadata owns the proposal). Do not change storage design otherwise.
3. Set explicit `READER_SIGNING_SECRET` in env templates and production; treat token fallback as dev-only.
4. Provide a persistent media cache volume; fix the VPS Caddy mount path or identify the live edge; ensure the edge does not compress Range/preview responses or spoof `X-Forwarded-For`.
5. Backfill legacy `file_size` so 20 MB routing is reliable.
6. Add an observable `MEDIA_*` error taxonomy (`cache_miss`, `cloud_too_big`, `mtproto_no_creds`, `mtproto_stream_timeout`, `token_expired`) with error-class-only logs.
7. Re-verify with a live authorized account before claiming playback fixed; static tests do not prove browser playback.
