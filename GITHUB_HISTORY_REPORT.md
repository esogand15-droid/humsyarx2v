# GitHub History Report

Status: regenerated from preserved investigation evidence after shared-root placeholders were detected.
Generated: 2026-11-29.
Repository: `d:\humsyarx project`.
Remote: `https://github.com/esogand15-droid/humsyarx2v.git`.

## Scope and safety

This report documents a read-only GitHub history investigation for the Telegram media regression mission.

- No application source was modified by this investigator.
- No tokens, `.env` values, or credential-bearing URLs are reproduced.
- No destructive git operation, commit, or push was performed by this investigator.
- Safe `git fetch --prune origin` was run and completed with exit code 0.

## Verified repository state at Stage A

| Item | Value |
|---|---|
| Branch | `main` |
| HEAD | `14a3268eb038d57abfd789ed6c60cf67fb5545e7` |
| HEAD subject | `perf+fix: resolve prod slowness, OOM crash and bot network-error spam` |
| Local `main` | `14a3268` |
| `origin/main` | `14a3268` |
| `origin/HEAD` | `refs/heads/main` |
| Tracking state | `main...origin/main`, none ahead/behind |
| Staged changes at Stage A | 0 |
| Working tree at Stage A | 78 changes: 68 modified, 10 untracked |

Later swarm activity moved the shared root to a synchronization branch and added focused commits; this report preserves the Stage A evidence used for regression correlation.

## Remote and refs

- One remote: `origin`.
- Remote URL: requested GitHub repository `esogand15-droid/humsyarx2v`.
- Remote refs observed after safe fetch:
  - `refs/remotes/origin/HEAD -> 14a3268`
  - `refs/remotes/origin/main -> 14a3268`
  - `refs/remotes/origin/webapp-v4-unify -> 7b5de08`

Relevant local refs:

- `main -> 14a3268`
- `webapp-v4-unify -> 7b5de08`
- `wa/stability -> 0ce0076`
- `wa/ds-v2 -> a7b21e5`
- `wa/w3-shell -> 2d0bac7`
- `wa/w3-ai -> 411596f`
- `wa/w3-landing -> eb5d3d1`
- `wa/w3-schedule -> 366936a`
- `wa/w3-perf -> 6a1f1ab`
- `wa/w4-account -> 991cb25`
- `wa/w4-core -> 3c077df`

Later design-swarm branches present locally included `swarm-design-lead-e6c1be2d -> d3d35ca`, `swarm-frontend-account-b04460f9 -> 88d1e44`, `swarm-frontend-reader-a4a7abd4 -> c388f56`, and `swarm-motion-specialist-feb25115 -> e7384c9`.

## Mainline media chronology

| Date/time | Commit | Evidence |
|---|---|---|
| 2026-11-21 16:35 | `6694ec1` | Production platform baseline. Added `backend/api/telegram_send.py`, `resources.py`, `references.py`, `web_reader.py`, `storage.py`, deployment files, `requirements.txt`, and `.env.example`. |
| 2026-11-23 23:57 | `9b3afc8` | Audio routing and native ffmpeg in Docker. |
| 2026-11-24 03:29 | `0e04360` | Added `backend/services/telegram_downloader.py`; MTProto large-audio ingestion and PDF generation. |
| 2026-11-24 05:23 | `d4b2e4b` | Large m4a timeout and key failover fix. |
| 2026-11-25 00:04 | `e0ccfa5` | Core media delivery baseline: MTProto for files over 20 MB, Range support, disk cache, canonical MIME, preview TTL 600 s -> 21,600 s; added `backend/services/media_stream.py` and `tests/test_media_stream.py`. |
| 2026-11-25 00:17 | `7384b37` | Redesigned video/audio player with auto-recovery. |
| 2026-11-25 21:38 | `27295f8` | PDF page URLs live 3 h via `READER_URL_TTL_SEC`, silent refresh and re-sign/retry. |
| 2026-11-25 21:41 | `11ddb2b` | Video/voice continue across link expiry via proactive source swap. |
| 2026-11-26 04:47 | `6a1f1ab` | Route splitting, SW build hash v2, media M1 fix, PDF prefetch. |
| 2026-11-26 14:39 | `3c077df` | Wave 4A redesign of reader/media surfaces. |
| 2026-11-26 19:07 | `60d6bd3` | Voice continues in mini player after leaving reader. |
| 2026-11-27 01:26 | `f18826a` | Stalled Telegram chunk fix: per-chunk deadline, resume, player retry. |
| 2026-11-27 15:45 | `6478753` | Hardening touching `web_reader.py`, `web_ink.py`, API middleware, SW, and reader. |
| 2026-11-27 20:35 | `0022369` | Full `backend.*` import paths. |
| 2026-11-28 00:27 | `edd2e4a` | Telegram bot parity and Office/Slides viewer. |
| 2026-11-28 17:26 | `e4a1960` | Premium reader polish; floating video player and `lib/mediaHost.ts`. |
| 2026-11-28 19:26 | `a0bea6e` | Media handoff crash fix and thumbnail prewarm. |
| 2026-11-29 03:53 | `3344e02` | WebP cache, thumbnails, Server-Timing, MP4 faststart, MTProto warmup default enabled. |
| 2026-11-29 04:30 | `ffc9c35` | CI baseline refresh; storage reads off event loop for pages over 512 KB. |
| 2026-11-29 16:52 | `7b5de08` | v5 webapp unification; merged into `main` as `42db023`. |
| 2026-11-29 19:09 | `14a3268` | OOM/slowness/TimedOut fix; current Stage A HEAD and first strong regression candidate. |

`git merge-base --is-ancestor` confirmed all listed media commits through `7b5de08` are ancestors of `main`.

## Last known working implementation

Best commit-level candidate: `42db023`.

It contains the complete media stack through `e0ccfa5`, `7384b37`, `27295f8`, `11ddb2b`, `f18826a`, and `3344e02`, and precedes the only later Stage A mainline commit, `14a3268`.

Caveat: `14a3268` says production had already suffered slowness, OOM/code 137, and bot `TimedOut` spam before its fix. Therefore `42db023` is the best code rollback reference, but it is not runtime-verified healthy.

## First likely regression commit

`14a3268eb038d57abfd789ed6c60cf67fb5545e7`.

Why:

- Changed `MEDIA_MTPROTO_WARMUP` default from `1` to `0`.
- Made bootstrap strictly single-shot to avoid duplicate 192-index builds.
- Added static gzip skips and immutable cache headers.
- Added nginx direct static serving with stale root `/opt/humsyarx/miniapp/public`.
- Changed bot polling timeouts and Application cleanup.
- Added `.dockerignore` to reduce a reported ~240 MB build context.
- Commit message explicitly documents code 137, slow assets, and Telegram network-error spam.

This is a correlation, not proof. Other agents' architecture/security/infra findings must be combined.

## Renames and deletions

### `7b5de08`

- Deleted `miniapp/` entirely, including `miniapp/src/lib/telegram.js`, PWA assets, and service worker.
- Moved landing into `apps/landing/`.
- Moved shared assets into `shared-assets/`.
- CI matrix changed from `miniapp, webadmin` to `apps/landing, webadmin`.
- Caddy static paths changed from `/app/assets/*` to `/landing-assets/*`.
- Railway changed from `miniapp/**` to `apps/**` and `shared-assets/**`.

The stale nginx root added in `14a3268` is suspect because of this deletion.

### `4dc4f91`

- Repository tidy-up: root reports moved into `docs/`, stale prototype files and duplicate tooling deleted.
- Not a direct media-path regression, but changed report/config layout.

### `d1fef54`

- Consolidated service worker sources and avoided private/media caching.

## Dependency/config/deployment changes

- `requirements.txt`: added in `6694ec1`, no later Stage A mainline change observed.
- `package.json`: changed in `7b5de08` and `4dc4f91`.
- `railway.json`: changed in `7b5de08` for the new app layout.
- `.github/workflows/ci.yml`: changed in `7b5de08`.
- Deployment config changed in `e0ccfa5`, `4c9bae7`, `7b5de08`, and `14a3268`.
- `.env.example` added in `6694ec1`; key names included `TELEGRAM_TOKEN`, `TELEGRAM_API_ID`, and `TELEGRAM_API_HASH`; no values reproduced.

## Stage A uncommitted work to preserve

At Stage A, uncommitted media/config work included:

- removal of embedded MTProto fallback credentials in `backend/services/telegram_downloader.py`;
- updated `tests/test_telegram_downloader.py`;
- HTML escaping and shared-client await in `backend/api/telegram_send.py`;
- ephemeral reader secret fallback in `backend/api/routers/web_reader.py`;
- nginx static root correction from `miniapp/public` to `shared-assets`;
- Railway watch-path additions;
- `.env.example` and CI changes.

This work must not be reset, cleaned, or discarded.

## Safe commands used

```powershell
git -C "d:\humsyarx project" status --short --branch
git -C "d:\humsyarx project" remote -v
git -C "d:\humsyarx project" rev-parse --abbrev-ref HEAD
git -C "d:\humsyarx project" rev-parse HEAD
git -C "d:\humsyarx project" worktree list
git -C "d:\humsyarx project" fetch --prune origin
git -C "d:\humsyarx project" for-each-ref --format='...' refs/heads refs/remotes refs/tags
git -C "d:\humsyarx project" log --all --date=iso --pretty=format:'...'
git -C "d:\humsyarx project" show --stat --format=fuller --no-renames HEAD
git -C "d:\humsyarx project" show --name-status --format='' --find-renames <commit>
git -C "d:\humsyarx project" blame -L <range> HEAD -- <path>
git -C "d:\humsyarx project" merge-base --is-ancestor <commit> main
git -C "d:\humsyarx project" diff --stat --find-renames 42db023
git -C "d:\humsyarx project" diff HEAD -- <paths>
```
