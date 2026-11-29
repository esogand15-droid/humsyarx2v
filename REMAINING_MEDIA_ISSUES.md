# REMAINING_MEDIA_ISSUES.md

Generated: 2026-11-29 (QA agent `media-qa`). Regenerated from board evidence after the placeholder-doc regression.

## Blockers (must be resolved before playback can be certified)

1. **No authorized live target.** Local FastAPI (`:8000`) and Vite (`:5173`) were unreachable; no staging URL, production authorization, or dedicated test account was supplied. Browser automation was therefore not launched. Playback remains **unverified**.
2. **API cannot boot in this workspace as originally provided.** `python -c "from backend.api.main import app"` failed at import time because `MONGODB_URI` was not configured (`ValueError` in `backend/database/core.py:31`, exit 1). The local `.env` exposed only `GEMINI_API_KEYS`; no local database/Telegram configuration was available.
3. **No physical device evidence.** iPhone/iPad/Android behavior is described only from CSS source. No emulated browser session and no real-device run occurred. Do not convert the viewport matrix in `MEDIA_TEST_REPORT.md` into a pass/fail device claim.

## Observations requiring confirmation in an authorized environment

| Area | Static evidence | Risk / next check |
|---|---|---|
| Landing font assets | `npm.cmd --prefix apps/landing run build` warns that `/fonts/vazirmatn-arabic.woff2` and `/fonts/vazirmatn-latin.woff2` remain runtime-resolved. | Confirm those absolute paths are served in deployment; otherwise landing typography may 404. Not a media-player defect. |
| iPad landscape breakpoint | `apps/student/src/design/media.css` short-landscape override applies only for `max-width:1023px` and `max-height:520px`; a 1024×768 iPad uses base desktop rules. | Verify 16/9 stage height at 1024×768; adjust only after visual evidence. |
| Error/retry states | `MediaView.tsx` maps HTTP status to `expired`/`auth`/`rate`/`upstream`/`format`/`network` and performs a `Range: bytes=0-0` probe. | Exercise each state against a signed URL with real expired token/403/429/upstream failure; confirm retry preserves position and does not loop. |
| Large-file path | `backend/services/media_stream.py` and `telegram_send.py` implement disk cache + MTProto Range streaming for files over the 20 MB Bot API limit. | Unit tests pass with fakes, but real MTProto credentials/network and an actual >20 MB media item were unavailable. Verify 206, seek/resume, and cache promotion with real media once configured. |
| Environment parity | Targeted pytest used global Python because the repo `.venv` contains only pip. | CI/dev setup that assumes `.venv` will fail at `python -m pytest`. Install test dependencies in `.venv` or standardize on the global interpreter in documentation. |

## Tests that passed (baseline, not playback proof)

```powershell
python -m pytest -q tests/test_media_stream.py tests/test_telegram_downloader.py `
  tests/test_video_upload_contracts.py tests/test_tablet_pdf_reader_e2e.py `
  tests/test_wave4_pdf_reader.py
# 126 passed, 8 skipped, 2 warnings in 29.16s

python -m pytest -q tests/test_media_stream.py tests/test_telegram_downloader.py `
  tests/test_video_upload_contracts.py tests/test_tablet_pdf_reader_e2e.py `
  tests/test_wave4_pdf_reader.py tests/test_media_lifecycle_and_cache_safety.py
# 129 passed, 8 skipped, 2 warnings in 19.34s

python -m pytest -q --ignore=tests/test_dev_servers_empirical_challenge.py
# 1960 passed, 156 skipped, 5 warnings, 391 subtests passed (Stage F and Round 3)

npm.cmd run build      # exit 0; student + webadmin + landing
python -m compileall -q <487 .py files>  # exit 0
```

## Not yet tested / no claim made

- Real audio or video playback on any browser/OS.
- Range/206 behavior through the deployed proxy.
- Seeking in large files, background audio handoff, PiP, fullscreen, speed/volume persistence with real media.
- Visual clipping/overflow or touch-target behavior on emulated or physical viewports.
- Safari/iOS codec compatibility (e.g., MKV/webm variants listed in `canonical_media_mime`).

## Exit criteria for closing these issues

1. Authorized staging/local stack reachable with `MONGODB_URI`, Telegram credentials, and a known media fixture.
2. Playwright/Chrome session recording successful playback progression and 206 Range responses for desktop + the four listed mobile/tablet viewports.
3. At least one physical iOS and one physical Android smoke run before cross-device certification.
4. Console/network logs attached to `MEDIA_TEST_REPORT.md` with exact browser versions and viewport sizes.
