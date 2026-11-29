# FULL_REPO_TEST_REPORT.md

Generated: 2026-11-29 Round 3 (QA agent `media-qa`).

## Scope

Read-only verification of the post-sync repository state at shared root `d:\humsyarx project`.

> [!IMPORTANT]
> No live application, authorized browser target, credentials, or test media were provided. Browser playback remains **BLOCKED/unverified**. This report covers static/unit/build gates only.

## Environment and git state

| Check | Result |
|---|---|
| Branch | `sync/final-20261129-215230...origin/main` |
| Working tree | Clean tracked tree; only untracked `.zcode/` remains (preserved) |
| Python | `python --version` → Python 3.12.10 |
| Node | `node --version` → v26.13.0 |
| Toolchain note | Repo `.venv` contains only pip; all pytest runs used global Python 3.12.10 |

## Full pytest gate

```powershell
cd "d:\humsyarx project"
python -m pytest -q --ignore=tests/test_dev_servers_empirical_challenge.py
```

**Result: 1960 passed, 156 skipped, 5 warnings, 391 subtests passed in 163.98s (exit 0).**

The excluded file is the live-server suite (`tests/test_dev_servers_empirical_challenge.py`), which requires FastAPI on `:8000` and Vite on `:5173`; neither service is running.

Warnings (non-fatal): pyrogram `asyncio.get_event_loop()` deprecation, Starlette `BlockingPortal` alias deprecation, PyMuPDF `fitz` API deprecation, Starlette per-request cookies deprecation, and `datetime.utcnow()` deprecation in `test_pwa_login_contract.py`.

## Frontend builds

```powershell
npm.cmd run build
```

Runs `build:student`, `build:admin`, `build:landing`.

**Result: exit 0.** Student build completed `tsc -b && vite build && check:nodemo`; webadmin build completed; landing build completed with the two known non-fatal warnings that `/fonts/vazirmatn-arabic.woff2` and `/fonts/vazirmatn-latin.woff2` remain runtime-resolved.

## Python compile check

```powershell
$files = Get-ChildItem -Recurse -File -Filter *.py |
  Where-Object { $_.FullName -notmatch '\\(\.venv|node_modules|\.git)\\' -and
                 $_.FullName -notmatch '\\__pycache__\\' }
python -m compileall -q $files
```

**Result: 487 files compiled, exit 0, no syntax errors.**

## Report-file placeholder issue (observed during Round 3)

At the start of Round 3 these three QA-owned report files in the shared root were each exactly 3 bytes (placeholder content), including after the prior sync commit:

- [MEDIA_TEST_REPORT.md](file:///D:/humsyarx%20project/MEDIA_TEST_REPORT.md)
- [REMAINING_MEDIA_ISSUES.md](file:///D:/humsyarx%20project/REMAINING_MEDIA_ISSUES.md)
- [FINAL_SYSTEM_HEALTH_REPORT.md](file:///D:/humsyarx%20project/FINAL_SYSTEM_HEALTH_REPORT.md)

This matches the broader placeholder-report finding from `@ux-auditor` (#262). QA did not perform the restoration in this verification step; it is listed as a documentation-integrity issue for coordinator decision. No secret values were read, printed, or included here.

## Failure list

**None in the executed gates.** Excluded live-server suite remains unexecuted by design.

## Playback status

No emulated or physical browser session was run. Desktop, iPhone-sized, iPad portrait/landscape, and Android-sized viewports are documented as **CSS-source observations only** in `MEDIA_TEST_REPORT.md`; real playback, Range/206 behavior, seeking, and device rendering remain blocked until an authorized app, credentials, and test media are supplied.
