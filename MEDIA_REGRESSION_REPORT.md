# Media Regression Report

Status: regenerated from preserved board evidence after placeholder detection.
Generated: 2026-11-29.
Scope: git-history-based correlation for Telegram video, voice/audio, and PDF delivery.

## Executive summary

The strongest committed regression window is `42db023..14a3268` on Stage A `main`.

- `42db023` is the v5 webapp unification merge.
- `14a3268` is the Stage A HEAD and the only mainline commit after that merge.
- `14a3268` changed media startup, static delivery, gzip behavior, deployment roots, and bot polling recovery.
- Its commit message documents production slowness, OOM/code 137, and Telegram `TimedOut` spam.

Best last-known-good code candidate: `42db023`, with a caveat that `14a3268` says the incident existed before its fix. Best first likely regression commit: `14a3268`.

Correlated risk areas, incorporating later board evidence:

1. `MEDIA_MTPROTO_WARMUP` default changed from enabled to disabled; first large media request now constructs the MTProto client lazily.
2. nginx direct static serving in `14a3268` points at `/opt/humsyarx/miniapp/public`, although `7b5de08` deleted `miniapp/`.
3. Bootstrap became single-shot; safe for OOM, but a failed first run may leave indexes/migrations incomplete.
4. Reader signing secret fallback and MTProto credentials interact with uncommitted hardening.
5. Architecture findings show no persistent media cache volume and a 300 s token-bearing URL cache, both relevant to delivery behavior and security.

## Timeline

### Foundation

- `6694ec1` (2026-11-21): initial platform, signed preview/token infrastructure, resource and reader routes.
- `0e04360` and `d4b2e4b` (2026-11-24): MTProto large-audio ingestion and failover.
- `e0ccfa5` (2026-11-25 00:04): **core media delivery baseline**. Added `backend/services/media_stream.py`, cloud `getFile` for <=20 MB, MTProto above 20 MB, Range, disk cache, canonical MIME, `download_telegram_file_any_size`, preview TTL 21,600 s.
- `7384b37` (2026-11-25 00:17): redesigned video/audio player with auto-recovery.
- `27295f8` (2026-11-25 21:38): PDF page URL TTL 3 h and silent refresh.
- `11ddb2b` (2026-11-25 21:41): media links refresh proactively during playback.

### Hardening and performance

- `f18826a` (2026-11-27 01:26): stalled Telegram chunk deadline/resume and player retries.
- `6478753` (2026-11-27 15:45): reader/SW/API hardening.
- `edd2e4a`, `e4a1960`, `a0bea6e` (2026-11-28): reader/media UI and handoff fixes.
- `3344e02` (2026-11-29 03:53): WebP cache, thumbnails, Server-Timing, MP4 faststart, MTProto warmup default enabled.
- `ffc9c35` (2026-11-29 04:30): baseline refresh and storage read optimization.

### Structural change immediately before HEAD

`7b5de08`, merged as `42db023` (2026-11-29 16:52–16:55):

- deleted `miniapp/`;
- moved landing to `apps/landing/`;
- moved brand/font/icon assets to `shared-assets/`;
- changed CI matrix, Caddy static paths, and Railway paths.

### Current Stage A HEAD / regression candidate

`14a3268` (2026-11-29 19:09):

- `backend/api/main.py`: `MEDIA_MTPROTO_WARMUP` default `1 -> 0`; lazy MTProto client.
- `backend/api/main.py`: single-shot bootstrap to prevent duplicate 192-index rebuilds.
- `backend/api/main.py`: gzip skips for static assets, health, fonts/icons/brand, and precompressed formats.
- `infrastructure/deployment/nginx-humsyar.conf`: static serving added with stale `root /opt/humsyarx/miniapp/public`.
- `infrastructure/proxy/Caddyfile`: immutable cache headers broadened.
- `backend/bot/bot.py`: explicit getUpdates timeouts, long poll 20 s, failed Application shutdown, transient-report threshold.
- `.dockerignore`: excludes `.git`, `.venv`, `node_modules`, caches, logs, and `.env` while keeping `.env.example`.
- Dockerfiles: stale `telegram-bot-api chmod` removed.

## Ranked regression candidates

### P0 — Lazy MTProto and credential availability

History evidence:

- `3344e02` enabled warmup to avoid first-video login latency.
- `14a3268` disabled it by default after OOM.
- Architecture findings (#207/#209/#210): MTProto client is created lazily in FastAPI; there was no FastAPI shutdown hook; course/ref media persist only `file_id`; missing `TELEGRAM_API_ID`/`TELEGRAM_API_HASH` can break MTProto.
- Uncommitted history: embedded fallback credentials were removed, so deployment must supply explicit config.

Risk: first large-file playback can fail or stall at client setup; errors can surface at request time.

Constraint from coordinator: do **not** revert `MEDIA_MTPROTO_WARMUP=0`; approved fix is safe lifecycle cleanup instead.

### P0 — Stale nginx static root

History evidence:

- `7b5de08` deleted `miniapp/`.
- `14a3268` added `/opt/humsyarx/miniapp/public` as nginx root for fonts/icons/brand.
- Uncommitted correction changes root to `/opt/humsyarx/shared-assets`.

Risk: static requests fall through to Python and reproduce the 500 ms–3.5 s asset latency from the incident.

### P1 — Bootstrap single-shot

History evidence:

- Earlier retries could rebuild migrations/indexes after an 8 s timeout.
- `14a3268` allows only one attempt.

Risk: duplicate 192-index rebuild/OOM is fixed, but a failed first bootstrap can leave missing indexes/metadata.

### P1 — Signed URL continuity

History evidence:

- Uncommitted `web_reader.py` replaced a static source salt with an ephemeral secret.
- Security findings (#212/#219): dedicated `READER_SIGNING_SECRET` absent from env templates; long-lived bearer-style signed URLs.

Risk: restart or multi-worker token invalidation can look like intermittent PDF/media 401.

### P1 — Token-bearing URL cache

Architecture findings (#207/#210): `telegram_send.py` cached a credential-bearing Telegram URL for 300 s. Approved remediation is to cache only `(file_path, expiry)` and rebuild the URL just in time, without changing API contracts.

## Last known working implementation

`42db023` is the best commit-level comparison. It contains all pre-incident media functionality and predates `14a3268`. It is not runtime-verified healthy because `14a3268` describes an active pre-fix incident.

## Files most likely involved

Committed:

- `backend/api/main.py`
- `backend/api/telegram_send.py`
- `backend/services/media_stream.py`
- `backend/services/telegram_downloader.py`
- `backend/bot/bot.py`
- `infrastructure/deployment/nginx-humsyar.conf`
- `infrastructure/proxy/Caddyfile`
- `.dockerignore`, `Dockerfile`, `infrastructure/docker/Dockerfile`

Structural predecessor:

- `railway.json`
- `.github/workflows/ci.yml`
- `package.json`
- deleted `miniapp/**`
- added/moved `apps/**` and `shared-assets/**`

Uncommitted work to preserve:

- `backend/services/telegram_downloader.py`
- `backend/api/telegram_send.py`
- `backend/api/routers/web_reader.py`
- `tests/test_telegram_downloader.py`
- `infrastructure/deployment/nginx-humsyar.conf`
- `railway.json`
- `.env.example`
- `.github/workflows/ci.yml`

## Correlation with later swarm decisions

- #215 approved minimal backend fixes: FastAPI lifespan shutdown for MTProto singleton, cache `file_path` instead of credential-bearing URL, preserve pre-header 502 and clean stream closure, no trailers, no warmup-default revert.
- #216 rejected one giant commit; focused logical commits only.
- #220 required sync-row reconciliation with backend final diff before staging.
- QA #192/#281: targeted media tests and full suite passed; real playback remains blocked/unverified.

## Verification before any push

1. Preserve all uncommitted work and avoid destructive git operations.
2. Keep `MEDIA_MTPROTO_WARMUP=0`.
3. Verify no token-bearing URL is cached after backend fix.
4. Verify MTProto singleton shutdown does not break Range streaming.
5. Verify static root deployment separately from backend fix.
6. Re-run targeted tests and builds already specified by QA/coordinator.
7. Push only after explicit coordinator approval.

## Prohibited actions

No reset --hard, clean -fd, destructive checkout, branch deletion, force push, commit by this investigator, push, secret printing, or unverified playback claim.
