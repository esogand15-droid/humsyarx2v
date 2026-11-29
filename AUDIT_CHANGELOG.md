# Audit Changelog

All code, configuration, and test changes made during this audit are recorded chronologically here. No secret values are reproduced.

## Baseline
- Git HEAD at audit start: `14a3268`.
- Added `AUDIT_PROGRESS.md`, `AUDIT_FINDINGS.md`, `AUDIT_CHANGELOG.md`.

## Repairs applied
1. **Secrets / credentials**
   - `.env.example`: live-looking Telegram token, MongoDB URI credentials, admin ID, and Telegram API app credentials replaced with placeholders.
   - `backend/services/telegram_downloader.py`: removed hardcoded MTProto app credential fallbacks; missing credentials now raise a clear `RuntimeError`.
   - `tests/test_telegram_downloader.py`: updated the two tests that asserted the insecure fallback behavior to assert the new fail-closed behavior.

2. **Security hardening**
   - `backend/api/routers/web_reader.py` + `backend/services/pdf_renderer.py`: removed hardcoded reader signing secret; added env-driven secret resolver with ephemeral per-process fallback.
   - `backend/api/telegram_send.py`: awaits shared HTTP client; HTML-escapes user-controlled captions.
   - `backend/bot/start.py`: HTML-escapes user-provided names in all registration messages.
   - `backend/api/auth.py`: blacklist checks added to wa_session and x_init_data branches.
   - `backend/bot/admin.py`: null-safe `grade_rep` scope lookup.

3. **Reliability / correctness**
   - `backend/api/main.py`: single shielded bootstrap task replaces duplicated `wait_for` + retry.
   - `backend/database/migrations.py`: v6 migration is now invoked.
   - `backend/database/finance.py`, `backend/bot/bot.py`, `backend/bot/subscription.py`: broken dotted `__import__` calls replaced with direct imports.
   - `backend/services/image_jobs.py` + `backend/api/routers/web_ink.py`: TTL `created_at` fields now stored as BSON `datetime`.
   - `backend/services/storage.py`: cache reader registration, writer synchronization, and 0.5s eviction grace period fix the adversarial concurrency failure on Windows.
   - `backend/bot/bot.py`: `load_dotenv()` skipped under pytest / `HUMSYAR_SKIP_DOTENV=1`, eliminating env pollution of vault tests.

4. **Frontend / CI / deployment**
   - `apps/student/src/design/ui.css`: removed 5 redundant `!important` declarations; `ds:ratchet` now passes at `83/83`.
   - `.github/workflows/ci.yml`: Python 3.12, dependency install, `backend/` compile coverage, `tests/run_ci.py`, and `apps/student` in frontend matrix.
   - `railway.json`: watch patterns include canonical `backend/**`, `core/**`, `payments/**`, `ring/**`.
   - `infrastructure/deployment/nginx-humsyar.conf`: static `/fonts|/icons|/brand` root changed from retired `miniapp/public` to `shared-assets`.
   - `backend/api/main.py`: fixed malformed one-line `if` body in static asset header handling.

5. **New regression tests**
   - `tests/test_audit_regressions.py`: 11 tests covering bootstrap, migration, imports, secrets, TTL fields, HTML escaping, blacklist checks, and env-template scrubbing.

## Verification runs
- `npm.cmd --prefix apps/student run ds:ratchet`: PASSED (`hex 138/138`, `rgba 200/200`, `important 83/83`, `inline 250/250`, `physical 29/29`).
- `python -m compileall -q backend api db core payments qbank question_bank ring *.py`: PASSED for all directories (PowerShell passes `*.py` as a literal in this context).
- `pytest tests/test_audit_regressions.py -q --tb=short`: **11 passed**.
- `pytest tests/test_telegram_downloader.py tests/test_audit_regressions.py -q --tb=short`: **21 passed**.
- `unittest tests.test_challenger_w2_iter2_adversarial.TestLocalStorageDriverMultiReaderAdversarial` + `tests.test_wave4_pdf_reader.TestWave4StorageAndLruEviction`: **6 tests OK**.
- `npm.cmd --prefix webadmin run build`: PASSED (60 modules, 0 errors).
- `npm.cmd --prefix apps/landing run build`: PASSED (31 modules, 0 errors; two `/fonts/*.woff2` runtime-resolution notices).
- `npm.cmd --prefix apps/student run build`: PASSED (`tsc -b && vite build && check:nodemo`; 201 modules, `check:nodemo OK: 80 file(s)`).
- Full post-fix suite, `pytest tests --ignore=tests/test_dev_servers_empirical_challenge.py --tb=short -q`, definitive final run: **1957 passed, 156 skipped, 391 subtests passed, 0 failed, 5 warnings** (146.10s). The ignored file requires live Vite/FastAPI servers and was not startable in this environment. Warnings: two Starlette/anyio deprecations, one Pyrogram event-loop deprecation, one PyMuPDF `fitz` future warning, one test-side `datetime.utcnow()` deprecation.
- Line endings in touched files were restored to the repository's original style to keep the diff surgical: ~139 insertions / 98 deletions across 21 tracked files, plus 4 new untracked audit/regression files.
