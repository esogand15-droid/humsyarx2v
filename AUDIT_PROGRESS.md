# Audit Progress & Project Inventory

Generated: 2026-11-29
Scope: Full repository audit of `d:\humsyarx project` (HumsYar medical education platform: Telegram Bot + FastAPI + MongoDB + Student PWA + Landing + WebAdmin).

## Test & Build Baselines

### Pre-Edit
- `pytest tests --ignore=tests/test_dev_servers_empirical_challenge.py --tb=short -q` (with test env vars): **1942 passed, 4 failed, 156 skipped, 391 subtests passed** (131.66s).
  - Failures: 3 `VaultCrudTests` cases (env pollution from `bot.py` dotenv) and `test_high_concurrency_multi_reader_and_eviction_chaos` (`successful_reads == 10`, expected `> 50`).
- `python -m unittest tests.test_ai_key_failover -v` (isolated): **34 tests OK**.
- `npm.cmd --prefix webadmin run build`: PASSED.
- `npm.cmd --prefix apps/landing run build`: PASSED.
- `npm.cmd --prefix apps/student run build` (`tsc -b && vite build && check:nodemo`): PASSED (`80 files`).
- `npm.cmd --prefix apps/student run ds:ratchet -- --files`: FAILED (`important 88 / 83`).

### Post-Fix (partial, in order of execution)
- `npm.cmd --prefix apps/student run ds:ratchet`: PASSED (`important 83/83`, all other categories unchanged).
- `python -m compileall -q backend api db core payments qbank question_bank ring *.py`: PASSED for all directories (PowerShell does not expand `*.py` in this context).
- `pytest tests/test_audit_regressions.py -q --tb=short`: initially 10 passed / 1 failed (assertion count corrected), then final run: **11 passed**.
- `pytest tests/test_telegram_downloader.py tests/test_audit_regressions.py -q --tb=short`: **21 passed**.
- `unittest tests.test_challenger_w2_iter2_adversarial.TestLocalStorageDriverMultiReaderAdversarial.test_high_concurrency_multi_reader_and_eviction_chaos`: PASSED.
- Full post-fix suite (excluding the live-server-only `tests/test_dev_servers_empirical_challenge.py`), definitive final run on the final files: **1957 passed, 156 skipped, 391 subtests passed, 0 failed, 5 deprecation/future warnings** (146.10s). The ignored file requires live Vite/FastAPI servers and was not startable in this environment.

## Component Coverage Status

| Subsystem | Status | Notes |
|---|---|---|
| **Build / Deploy / CI / Config** | Audited + patched | `Dockerfile`, `railway.json`, `ci.yml`, `.gitignore`, `.env.example`, `vps.env.example`, `docker/*`, `infrastructure/*`; CI/Railway/nginx/env templates patched. |
| **Root Compatibility Shims** | Inventoried | Verified forwarding purpose via `README.md` and `tests/verify_wave1_shims.py`; left intact. |
| **Core (`backend/core/*`)** | Audited | `__init__`, `settings`, `access`, `rbac`, `errors`, `utils_crypto`, `features`, `content_scope`, `student_code`, `time_utils`, `audit`, `pagination`, `request_context`. |
| **Database (`backend/database/*`)** | Broad audit; residual items | `core.py`, `finance.py`, `migrations.py`, `wallet.py`, `content.py`, `rbac.py`, `prestige.py`, `ring.py`, `referral.py`, `ai_quiz.py` scanned via parent + delegated audit. Residual: hardcoded DB name, global ink mutation index. |
| **API Core & Routers (`backend/api/*`)** | Broad audit | `main`, `auth`, `telegram_send`, `web_login_core`, `rate_limit`, `serialize`, plus all major routers (including admin, subscription, AI, reader, ink, exam, lecture, quiz, payments). |
| **Services & Workers** | Broad audit; partial delegated coverage | `storage`, `media_stream`, `http_client`, `dunning`, `image_jobs`, `telegram_downloader`, `broadcast_service`, `audit`, `backup`, `ai_solver`, `pdf_renderer`, `office_viewer`, `render_worker`, etc. Some delegated audits stopped due to subagent quota errors; partial transcripts retained but not treated as verified findings. |
| **Telegram Bot (`backend/bot/*`)** | Broad audit | `bot`, `start`, `message_router`, `utils`, `admin`, `questions`, `subscription`, `subscription_admin`, and other modules. Patched HTML escaping, RBAC null guard, dotenv isolation, broken imports. |
| **Scripts (`scripts/*`)** | Audited selectively | `data_health.py`, `content_forks.py`, `qbank_import_cli.py`, `migrate_round1.py`; no changes. |
| **Frontends** | Broad audit; patched ratchet | Student screens/reader/AI/CSS, WebAdmin pages, landing source. `ds:ratchet` fixed; no other verified frontend changes applied. |
| **Test Suite** | Baseline + new tests + final verification | Added `tests/test_audit_regressions.py`; updated `tests/test_telegram_downloader.py` for new fail-closed credential behavior. Final suite: 1957 passed / 0 failed. |
