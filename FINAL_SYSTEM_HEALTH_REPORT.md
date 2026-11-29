# FINAL_SYSTEM_HEALTH_REPORT.md

Generated: 2026-11-29 (QA agent `media-qa`). Regenerated from board evidence and captured logs after the placeholder-doc regression.

> [!WARNING]
> This is a **baseline health snapshot**, not a production sign-off. The application could not boot in the original workspace without `MONGODB_URI`, and no authorized live target/test account was available. **Playback is unverified.**

## Health summary

| Area | Status | Evidence |
|---|---|---|
| Backend media/proxy/reader/downloader unit tests | GREEN | 126 passed, 8 skipped; Stage C re-gate 129 passed, 8 skipped; focused lifecycle/cache 3 passed |
| Full pytest (excluding live-server suite) | GREEN | 1960 passed, 156 skipped, 5 warnings, 391 subtests passed in Stage F final and Round 3 |
| Student frontend build | GREEN | `tsc -b && vite build && check:nodemo`; exit 0 |
| Landing frontend build | GREEN with warning | exit 0; two runtime-resolved `/fonts/*` warnings |
| Webadmin frontend build | GREEN | exit 0 |
| Python compileall | GREEN | 487 files, exit 0 |
| FastAPI import / runtime boot | BLOCKED in original environment | `MONGODB_URI` missing; import exited 1 |
| Local HTTP services | DOWN | ports 8000/5173/3000 not listening; probes refused |
| Browser/device playback | BLOCKED | no authorized app/account; no browser session launched |
| Secrets exposure | No secret values printed by QA | Only env key names inspected; no tokens/credentials disclosed |

## Exact verification commands and results

All commands were run from `d:\humsyarx project` in PowerShell.

### Availability

```powershell
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -in 8000,3000,5173,4173,8080,5432,6379 }
# no rows

Invoke-WebRequest http://127.0.0.1:8000/health -TimeoutSec 3
Invoke-WebRequest http://127.0.0.1:8000/openapi.json -TimeoutSec 3
Invoke-WebRequest http://127.0.0.1:5173/ -TimeoutSec 3
Invoke-WebRequest http://127.0.0.1:3000/ -TimeoutSec 3
# all: "Unable to connect to the remote server"
```

### Python

```powershell
python --version                         # Python 3.12.10
.venv\Scripts\python.exe --version       # Python 3.12.10
python -m pytest --version               # pytest 9.2.0
.venv\Scripts\python.exe -m pytest ...   # ERROR: No module named pytest
.venv\Scripts\python.exe -m pip list --format=columns
# only pip installed in repo venv

python -m pytest -q tests/test_media_stream.py tests/test_telegram_downloader.py `
  tests/test_video_upload_contracts.py tests/test_tablet_pdf_reader_e2e.py `
  tests/test_wave4_pdf_reader.py
# 126 passed, 8 skipped, 2 warnings in 29.16s (exit 0)

python -m pytest -q tests/test_media_stream.py tests/test_telegram_downloader.py `
  tests/test_video_upload_contracts.py tests/test_tablet_pdf_reader_e2e.py `
  tests/test_wave4_pdf_reader.py tests/test_media_lifecycle_and_cache_safety.py
# 129 passed, 8 skipped, 2 warnings in 19.34s (exit 0)

python -m pytest -q tests/test_media_lifecycle_and_cache_safety.py
# 3 passed in 13.15s (exit 0)

python -c "from backend.api.main import app; print('app import OK routes=', len(app.routes))"
# ValueError: MONGODB_URI در متغیرهای محیطی تنظیم نشده است! (exit 1)
```

### Frontend

```powershell
npm.cmd --prefix apps/student run build
# exit 0; vite 5.4.21; 201 modules; built in 4.66s
# [check:nodemo] OK: 80 file(s) in dist, 0 demo/mock markers

npm.cmd --prefix apps/landing run build
# exit 0; warning: two /fonts/* assets remain runtime-resolved

npm.cmd --prefix webadmin run build
# exit 0
```

### Full-repo gates

```powershell
python -m pytest -q --ignore=tests/test_dev_servers_empirical_challenge.py
# Stage F final: 1960 passed, 156 skipped, 5 warnings, 391 subtests passed in 145.78s (exit 0)
# Round 3:      1960 passed, 156 skipped, 5 warnings, 391 subtests passed in 163.98s (exit 0)

npm.cmd run build
# exit 0 for student + webadmin + landing; landing font warnings persist

python -m compileall -q <487 files>
# exit 0, no syntax errors
```

The first full-repo gate was RED with 10 failures: six stale design/nav/landing source-text assertions and four MongoDB isolation tests. The design issues were remediated by a scoped AppBar CSS fix plus semantic test updates; the Mongo failures were traced to import-time `MONGODB_URI=.../medicalbot` in test harness modules, fixed by switching those defaults to `mongodb://127.0.0.1:27017/humsyar_test`. After remediation, all gates above passed. QA's approved test-harness edits were limited to four test files.

## Cross-agent correlation inputs (read-only, not independently validated by QA)

- `media-history` (#195, #211): commit `14a3268` changed `MEDIA_MTPROTO_WARMUP` default 1→0, disabled duplicate bootstrap, added static-cache middleware skips, and nginx static serving rooted at stale `miniapp/public`; `7b5de08` deleted `miniapp/` in favor of `shared-assets/`.
- `backend-media` (#196): stream core (`telegram_send.py:187-254`, `media_stream.py:319-409`) passes Range through, emits content headers, uses pyrogram 2.2.26 `stream_media(message, limit, offset)` chunk counts; signed preview TTL 21600 and Range guard present.
- `frontend-media` (#193): signed URL refresh ~120s early; shared media host preserves elements; unreferenced helper hardcodes `/student/pdf.worker.min.mjs` and `/student/cmaps/` under configurable `VITE_BASE`; production PDF path is watermarked WebP manifest reader.
- `infra-net` (#261): media cache has no persistent volume; VPS compose mount path/Caddy 50MB cap/global gzip remain open; nginx download/office routes still inherit 300s timeouts.
- `backend-media` (#268): preview HMAC derives from bot token; signed page/office-asset endpoints do not re-run entitlement guards; XFF trust deferred pending proxy-hop confirmation.

QA did not modify application code for those findings and did not verify any playback claim arising from them.

## Go/no-go recommendation

**NO-GO for playback/deployment certification in the current environment.**

Minimum gates before GO:

1. Configure `MONGODB_URI` and required Telegram/storage credentials in an authorized environment; confirm the API imports and `/health` responds.
2. Obtain explicit authorization for browser testing and a dedicated test account with known media.
3. Re-run targeted media tests and all frontend builds after any code changes.
4. Run browser checks across desktop, iPhone portrait/landscape, iPad portrait/landscape, and Android-sized emulated viewports; attach network/console evidence showing Range 206 and progressing playback.
5. Add at least one physical iOS and Android smoke run before cross-device claims.

## Owned deliverables

- [MEDIA_TEST_REPORT.md](file:///D:/humsyarx%20project/MEDIA_TEST_REPORT.md)
- [REMAINING_MEDIA_ISSUES.md](file:///D:/humsyarx%20project/REMAINING_MEDIA_ISSUES.md)
- [FINAL_SYSTEM_HEALTH_REPORT.md](file:///D:/humsyarx%20project/FINAL_SYSTEM_HEALTH_REPORT.md)
- [FULL_REPO_TEST_REPORT.md](file:///D:/humsyarx%20project/FULL_REPO_TEST_REPORT.md)
