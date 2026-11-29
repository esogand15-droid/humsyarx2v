# SECRET_EXPOSURE_CONTAINMENT

## Scope and safety

Owner: `@sec-config`
Project root: `d:\humsyarx project`
Mode: read-only scan of tracked repository files and tracked/all generated reports. No secret values, tokens, credential-bearing URLs, or screenshot contents are reproduced in this report, on the swarm board, or in logs.

The screenshot supplied in Round 3 visibly contained live-looking credentials. They must be treated as compromised regardless of whether the same values remain in tracked files.

## Method

- Used `git ls-files -z` from the shared root and scanned only tracked files.
- Scanned 875 tracked paths; 827 were UTF-8 text and eligible for content pattern matching. No tracked file exceeded the 6 MiB scan cutoff and none contained NUL bytes requiring binary exclusion.
- Pattern families checked: Telegram bot tokens, credentialed MongoDB URIs, Telegram API ID/hash assignments, admin ID assignments, generic token/secret/password/key assignments, bearer tokens, Google/OpenAI/GitHub key shapes, JWT shapes, Telegram credential-bearing file URLs, signed query URLs, and private-key blocks.
- Candidate values were never printed. Context was inspected only through value-redacted output. The only metadata retained for findings is file path, line number, pattern family, variable name where safe, and a classification.

## Result summary

**Outcome: initial FAIL for `docs/DEPLOYMENT_GUIDE.md`; FINAL PASS after sanitization and full report restoration.**

22 raw secret-shaped matches were found:
- 7 credentialed MongoDB URI shapes
- 8 Telegram credential-bearing file URL constructions or examples
- 2 Telegram API ID assignments
- 2 bearer token examples
- 2 admin ID assignments
- 1 Telegram API hash assignment

After classification:
- **1 live-looking credential cluster remains** in `docs/DEPLOYMENT_GUIDE.md` at lines 45, 47, 48, and 53–54. This is the tracked documentation set containing a credentialed MongoDB URI, a Telegram-token-shaped value, and a 32-hex Telegram API hash assignment. Values are intentionally not reproduced here.
- All other matches are placeholders, local-only examples, test/mock fixtures, or source-code URL construction from environment variables rather than embedded credentials.
- The tracked worktree is currently clean at `4ed2dcd`; therefore the live-looking documentation values are committed in history as well as present in the working tree.

## High-risk confirmed locations

| File | Lines | Classification | Evidence without values |
|---|---:|---|---|
| `docs/DEPLOYMENT_GUIDE.md` | 45, 47, 48, 53, 54 | Critical — live-looking credential cluster | Credentialed Mongo URI, Telegram-token-shaped value, Telegram API ID, and 32-hex API hash assignment in a deployment example block |
| `.env.example` | 6, 8, 11, 20, 21 | Placeholder | Telegram token, admin ID, Mongo URI, API ID/hash all use explicit placeholder text |
| `vps.env.example` | 12, 14, 17, 18, 20 | Placeholder | Password/Mongo URI/token/ID fields use explicit placeholder or blank values |
| `infrastructure/deployment/vps.env.example` | 12, 14, 17, 18, 20 | Placeholder | Same template pattern as the root VPS example |
| `infrastructure/docker/docker-compose.vps.yml` | 21, 80 | Safe interpolation | Mongo URI uses `${...}` environment interpolation, not embedded credentials |

## Non-secret source constructions and examples

These locations match patterns because they build or describe Telegram file URLs containing a runtime credential segment; they do not embed a live token:

- `backend/api/telegram_send.py:153`, `:289`
- `backend/api/routers/subscription_management.py:938`
- `backend/services/telegram_file_rename_service.py:34`, `:37`
- `MEDIA_FIX_CHANGELOG.md:34`
- `tests/test_media_lifecycle_and_cache_safety.py:47`, `:98`

Bearer-token examples that are placeholders/tests:
- `docs/IMAGE_SETUP_GUIDE.md:59`
- `tests/test_w9_providers.py:155`

Test/mock credential shapes:
- `tests/test_ai_voice_image_m8.py:958–959`
- `tests/test_audit_regressions.py:87`

## Rescan after deployment-guide sanitization

`@sync-github` restored placeholders in `docs/DEPLOYMENT_GUIDE.md` after the initial scan. A second value-suppressing scan was run with the same scripts.

- Result: **PASS for the tracked worktree as currently restored/sanitized**.
- `docs/DEPLOYMENT_GUIDE.md` no longer contains the live-looking credential cluster; the formerly high-risk lines are now explicit template values. Raw regex matches remain only because the example is structured like a Mongo URI, but value-suppressed classification confirms placeholders.
- Counts after rescan: 875 tracked paths, 827 text files scanned, 21 raw matches (down from 22). No Telegram token-shaped value remains.
- All remaining high-risk raw matches were reclassified as placeholders/templates: `.env.example:11`, `docs/DEPLOYMENT_GUIDE.md:47`, `vps.env.example:14,20`, `infrastructure/deployment/vps.env.example:14,20`, `infrastructure/docker/docker-compose.vps.yml:21,80`.
- The raw-match scanner intentionally over-reports template URIs/IDs; the value-suppressed classification is the controlling result.

Rotation of the compromised screenshot values is still mandatory: local sanitization does not undo prior exposure.

## Verification after remaining report restoration

Coordinator requested a second pass after restoration of 14 docs by `@sync-github`.

Status: **FINAL PASS**. All 14 placeholder report paths were restored/regenerated (the coordinator declared restoration complete in #293; the report-size check found 0 placeholder files among 17 tracked/untracked report paths). The final value-suppressed tracked-file scan found 875 tracked paths, 827 text files, 22 raw matches; the single additional raw match versus the earlier rescan is a redacted Telegram file URL construction in `TELEGRAM_MEDIA_ARCHITECTURE.md:59`, classified non-secret. `docs/DEPLOYMENT_GUIDE.md:47` still matches the generic Mongo URI shape only because it is a documented placeholder template; explicit placeholder classification confirms it is safe. No live-looking secret value remains in tracked files. Rotation remains mandatory for previously exposed credentials.

## Required containment actions

1. **Rotate first.** Treat the screenshot credentials and the `docs/DEPLOYMENT_GUIDE.md` cluster as compromised:
   - Telegram bot token
   - MongoDB credentials / URI
   - Telegram API hash
   - Telegram API ID and admin ID are identifiers, not secret keys, but must be rotated/reissued where operationally possible because they were exposed alongside secrets.
2. **Scrub tracked documentation.** Replace the deployment guide credential block with explicit placeholders only. Keep no live-looking values in tracked docs.
3. **Do not rewrite history during this round.** The coordinator explicitly ruled out history rewrite. Rotation is the containment control for values already committed.
4. **Never commit `.env` or live values.** Keep `.env.example` and VPS templates placeholder-only.
5. **Add CI secret scanning.** Run a value-suppressing scanner on tracked files and generated reports; fail the build on live-looking Telegram tokens, credentialed Mongo URIs, private-key blocks, and 32-hex API hashes in docs.
6. **Post-restoration gate.** Re-run the scan after `@sync-github` finishes doc restoration and report only PASS/FAIL plus file paths — never values.

## Exact scan commands used

```powershell
python "C:\Users\Amir\.gemini\antigravity\brain\96224b86-0098-4f0a-a7e2-99dd1aa071ce\scratch\scan_secrets.py"
python "C:\Users\Amir\.gemini\antigravity\brain\96224b86-0098-4f0a-a7e2-99dd1aa071ce\scratch\print_findings_metadata.py"
python "C:\Users\Amir\.gemini\antigravity\brain\96224b86-0098-4f0a-a7e2-99dd1aa071ce\scratch\classify_secret_shapes.py"
python "C:\Users\Amir\.gemini\antigravity\brain\96224b86-0098-4f0a-a7e2-99dd1aa071ce\scratch\print_redacted_context.py"
python "C:\Users\Amir\.gemini\antigravity\brain\96224b86-0098-4f0a-a7e2-99dd1aa071ce\scratch\print_env_template_redacted.py"
python "C:\Users\Amir\.gemini\antigravity\brain\96224b86-0098-4f0a-a7e2-99dd1aa071ce\scratch\print_doc_and_compose_redacted.py"
git -C "d:\humsyarx project" ls-files
git -C "d:\humsyarx project" status --porcelain -- '*.md' '*.txt' 'docs/**'
```

All output shown to agents was value-suppressed or metadata-only. No secret value was emitted by this audit.
