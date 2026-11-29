# MEDIA_TEST_REPORT.md

Generated: 2026-11-29 (QA agent `media-qa`). Regenerated from board evidence and captured logs after the placeholder-doc regression.

## Scope and status

This report records the observable baseline for media playback, streaming/proxy behavior, reader/downloader services, and responsive layouts in `d:\humsyarx project`.

> [!IMPORTANT]
> **Real playback is NOT verified.** No reachable local application, production URL with authorization, or test account was provided. Browser automation against an external production site was not attempted. Emulated/physical coverage and blocked checks are listed below.

## Environment baseline

| Check | Exact command | Result |
|---|---|---|
| Local ports | `Get-NetTCPConnection -State Listen \| Where-Object { $_.LocalPort -in 8000,3000,5173,4173,8080,5432,6379 }` | No listeners |
| FastAPI health | `Invoke-WebRequest http://127.0.0.1:8000/health` | Connection refused |
| FastAPI OpenAPI | `Invoke-WebRequest http://127.0.0.1:8000/openapi.json` | Connection refused |
| Vite dev | `Invoke-WebRequest http://127.0.0.1:5173/` | Connection refused |
| Alt frontend | `Invoke-WebRequest http://127.0.0.1:3000/` | Connection refused |
| Toolchain | `python --version`, `.venv\Scripts\python.exe --version`, `node --version` | Python 3.12.10 (both), Node v26.13.0 |
| Repo venv | `.venv\Scripts\python.exe -m pip list --format=columns` | Only `pip` installed; pytest unavailable in `.venv` |
| Global pytest | `python -m pytest --version` | pytest 9.2.0 |
| Local secret surface | key names from `.env` only | Only `GEMINI_API_KEYS`; no `MONGODB_URI`, Telegram credentials, or authorized test account |
| API import smoke | `python -c "from backend.api.main import app; print(...)"` | Failed: `ValueError: MONGODB_URI ... تنظیم نشده است!` (exit 1) |

## Safe static/backend verification

### Targeted pytest (media/proxy/reader/downloader)

```powershell
python -m pytest -q tests/test_media_stream.py tests/test_telegram_downloader.py `
  tests/test_video_upload_contracts.py tests/test_tablet_pdf_reader_e2e.py `
  tests/test_wave4_pdf_reader.py
```

**Baseline: 126 passed, 8 skipped, 2 warnings in 29.16s (exit 0).**

After the approved backend media fixes:

```powershell
python -m pytest -q tests/test_media_stream.py tests/test_telegram_downloader.py `
  tests/test_video_upload_contracts.py tests/test_tablet_pdf_reader_e2e.py `
  tests/test_wave4_pdf_reader.py tests/test_media_lifecycle_and_cache_safety.py
```

**Re-gate: 129 passed, 8 skipped, 2 warnings in 19.34s (exit 0).**

Focused new tests:

```powershell
python -m pytest -q tests/test_media_lifecycle_and_cache_safety.py
```

**Result: 3 passed in 13.15s (exit 0).** They verify that the cache never stores a token-bearing URL, that FastAPI lifespan shutdown stops the MTProto singleton, and that cloud-stream error logs contain only the exception class. These are unit-level guarantees, not playback proof.

First attempt with `.venv\Scripts\python.exe -m pytest ...` failed with `No module named pytest` (exit 1); global Python 3.12.10 was used for all pytest results above.

### Frontend builds

```powershell
npm.cmd --prefix apps/student run build
```

**Result: exit 0.** `tsc -b && vite build && node scripts/check-nodemo.mjs` completed; Vite 5.4.21 transformed 201 modules in 4.66s. `[check:nodemo] OK: 80 file(s) in dist, 0 demo/mock markers.`

```powershell
npm.cmd --prefix apps/landing run build
```

**Result: exit 0.** Warning: `/fonts/vazirmatn-arabic.woff2` and `/fonts/vazirmatn-latin.woff2` remain runtime-resolved. Not a media-player defect.

```powershell
npm.cmd --prefix webadmin run build
```

**Result: exit 0.**

### Stage F / Round 3 full-repo gates

```powershell
python -m pytest -q --ignore=tests/test_dev_servers_empirical_challenge.py
# Stage F final: 1960 passed, 156 skipped, 5 warnings, 391 subtests passed in 145.78s (exit 0)
# Round 3:      1960 passed, 156 skipped, 5 warnings, 391 subtests passed in 163.98s (exit 0)

npm.cmd run build                        # exit 0 for student + webadmin + landing
python -m compileall -q <487 .py files>  # exit 0, no syntax errors
```

The excluded live-server suite requires FastAPI/Vite on ports 8000/5173, which were not running.

## Source-level evidence (not runtime proof)

- `backend/services/media_stream.py` documents the 20 MB Bot API `getFile` limit, disk-cache `FileResponse` path, and MTProto Range-aware streaming fallback.
- `backend/api/telegram_send.py` `proxy_telegram_preview` selects cache/disk/MTProto/cloud proxy and advertises `Accept-Ranges: bytes` with `Content-Range` handling.
- `apps/student/src/screens/reader/MediaView.tsx` implements the HTML media element UI, error classification (`expired`, `auth`, `rate`, `upstream`, `format`, `network`), retry, `Range: bytes=0-0` probe, speed/volume/seek/fullscreen/PiP controls, and background audio handoff.
- `apps/student/src/design/media.css` defines the responsive rules below.

These observations establish that code paths exist and compile/unit-test, but **do not prove** real playback.

## Viewport coverage matrix

All rows are **static CSS source inspection only**; no emulated or physical browser session was possible.

| Target | Typical viewport | Evidence from source | Runtime status |
|---|---|---|---|
| Desktop | 1440×900 / 1920×1080 | `.vstage` is 16/9 with `max-height: calc(100dvh - 210px)`; at `min-width:1280px`, `max-height: calc(100dvh - 230px)` ([media.css](file:///D:/humsyarx%20project/apps/student/src/design/media.css#L204-L210), [media.css](file:///D:/humsyarx%20project/apps/student/src/design/media.css#L1023-L1026)) | **BLOCKED** – no browser/app |
| iPhone portrait | 390×844, 375×667 | `@media (max-width:767px)` removes stage radius/shadow, hides optional controls/hints, 66×66 big controls, bottom safe-area padding ([media.css](file:///D:/humsyarx%20project/apps/student/src/design/media.css#L900-L974)); small-phone rules at ≤380px ([media.css](file:///D:/humsyarx%20project/apps/student/src/design/media.css#L975-L984)) | **BLOCKED** – no emulated browser/device |
| iPhone landscape | 844×390 | `@media (max-width:1023px) and (orientation:landscape) and (max-height:520px)` fills `calc(100dvh - 64px)`, hides metadata/hint, applies safe-area insets ([media.css](file:///D:/humsyarx%20project/apps/student/src/design/media.css#L987-L1007)) | **BLOCKED** |
| iPad portrait | 768×1024 | Shell tablet layout at `min-width:768px`/`max-width:1023px` ([shell.css](file:///D:/humsyarx%20project/apps/student/src/design/shell.css#L120)); base 16/9 media stage remains | **BLOCKED** |
| iPad landscape | 1024×768 | Shell desktop layout at `min-width:1024px` ([shell.css](file:///D:/humsyarx%20project/apps/student/src/design/shell.css#L113)); short-landscape override does not apply at 1024×768 | **BLOCKED** |
| Android-sized | 360×800 / 412×915 | Phone rules plus `@media (hover:none)` 6px seek track and hover suppression ([media.css](file:///D:/humsyarx%20project/apps/student/src/design/media.css#L1009-L1021)) | **BLOCKED** |

No physical device testing was performed. No Playwright/Puppeteer session was launched.

## Playback verification checklist (all blocked)

| Capability | Status | Why |
|---|---|---|
| Load a signed media URL in a real browser with an authorized account | BLOCKED | No reachable app/credentials |
| Confirm `206 Partial Content` + `Accept-Ranges` in browser/network panel | BLOCKED | No reachable app |
| Start playback and observe non-zero `currentTime` / decoded frames | BLOCKED | No reachable app/test media |
| Seek in a >20 MB video and observe resume | BLOCKED | No reachable app/test media |
| Verify error classification/retry states | BLOCKED | No reachable app; only unit tests |
| Background audio continuation via mini player | BLOCKED | No reachable app |
| Fullscreen / PiP / speed / volume / keyboard controls | BLOCKED | No reachable app |
| Safari/iOS and Chrome/Android real-device behavior | BLOCKED | No physical devices/provisioning |

## Reproducible next steps once an authorized environment exists

1. Obtain explicit authorization for a staging app URL and a dedicated test account with a known media item, or start a local stack with `MONGODB_URI`, Telegram credentials, and storage configured.
2. Start `uvicorn api.main:app --reload` and `npm --prefix apps/student run dev`; verify `http://127.0.0.1:8000/health` and `http://127.0.0.1:5173/student/`.
3. Run browser automation only against that authorized target and capture screenshots plus console/network logs for desktop, iPhone portrait/landscape, iPad portrait/landscape, and Android-sized viewports.
4. Assert Range requests return 206 and actual playback progresses; record codec/container and browser versions.
5. Repeat on physical iOS/Android devices before claiming cross-device playback verified.
