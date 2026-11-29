# Motion & Interaction Audit — HamsYar

Scope: `apps/student` and `webadmin` frontends. Implementation ownership was limited to `apps/student/src/design/motion.css`; this document records findings for all other motion code without changing files owned by other workers. Direction follows `DESIGN_DIRECTION.md`: **evolve** the existing Persian RTL clinical-glass identity with calm, purposeful transform/opacity motion (120–220ms, exits ≈65% of entries, no decorative bouncing).

## 1. Inventory

### Central motion system (student)
| Location | Responsibility | Notes |
| --- | --- | --- |
| `apps/student/src/design/motion.css` | Tokens (`--mo-*`), sheets, scrim, toasts, banners, popovers, stagger rows, press feedback, theme cross-fade, reduced-motion net | Loaded last in `src/main.tsx`, so it overrides older sheets. |
| `apps/student/src/lib/motion.ts` | `MOTION`, `prefersReducedMotion()`, `usePresence()`, `useVirtualKeyboard()` | JS only keeps exiting overlays mounted; reduced-motion unmount is immediate. |
| `src/components/Sheet.tsx` | Drag-to-dismiss, focus restore, scroll lock | Drag uses pointer transform with `transition:none`; snap-back uses `--mo-ease-spring`. |
| `src/App.tsx` | `ScrollToTop` (instant) and `RouteEntrance` (WAAPI opacity only, 200ms, reduced-motion guard) | Already transform/opacity-only. |
| `src/design/components/index.tsx`, `src/layout/TabBar.tsx` | `requestAnimationFrame` used to enable one-time segmented-control entrance | Not continuous animation. |
| `webadmin/src/ui.jsx`, `src/pages/*` | Toast timers, focus scheduling, debounce/poll timers | No JS animation libraries; motion lives in CSS. |

### CSS animation families
- **Core overlays/feedback (`motion.css`)**: `mo-fade-in/out`, `mo-sheet-in/out`, `mo-swap-in`, `mo-toast-in/out`, `mo-banner-in/out`, `mo-pop-in/out`, `mo-row-in`. All use transform/opacity only (the sheet exit is transform-only at full opacity).
- **Student legacy/shared (`ui.css`, `shell.css`, `components.css`, `glass.css`, `media.css`, `brand.css`, `base.css`)**: page/card/toast entrances, loading spinner, skeleton shimmer, brand hover scale, keyboard lens, segmented-control and badge bump, audio-player pulse/ring/wave.
- **Student screens**: reader text-match pulse, thumb shimmer, voice-note armed/pulse/blink/spin, inserted-page entrances, AI chat breathing/typing, auth spinner/cursor blink, exam/schedule progress bars, floating/mini video player drag+settle.
- **Webadmin (`styles.css`)**: drawer in/out, fade/pop/palette/toast entrances, skeleton shimmer, analytics/data bars, dashboard `dw-rise`, live-dot pulses, long-content transitions. Webadmin has its own duplicate reduced-motion blocks; it does not import student `motion.css`.

Rough scale: ~85 distinct `@keyframes` families across the two frontends; ~30 declarations use `infinite` loops (mostly legitimate loading/skeleton/audio-recording indicators, plus decorative pulses/rings in shared sheets).

### Reduced-motion coverage (pre-change)
- Student already had broad guards in `base.css`, `ui.css`, `motion.css`, `components.css`, `glass.css`, `media.css`, `shell.css`, most AI/reader/auth/account/schedule files.
- Webadmin had guards at `styles.css:485`, `573`, `774`, `1012`, `1301`, `1475`, `1544`.
- `lib/motion.ts` and `App.tsx` check `prefers-reduced-motion` before scheduling exit delays or WAAPI entrance.

## 2. Issues found

| # | Severity | Finding | Action |
| --- | --- | --- | --- |
| 1 | Medium | `motion.css` used a 260ms spring with overshoot (`--mo-ease-spring: cubic-bezier(.32,1.18,.42,1)`) and sheet exit faded to `opacity:0.6`, conflicting with the calm 120–220ms direction and leaving partially transparent overlays. | Normalised sheet to 220ms ease-out; exit is 140ms transform-only at full opacity. Kept `--mo-ease-spring` name as a calm alias so callers such as `Sheet.tsx` don't break. |
| 2 | Medium | Several hard-coded overlay timings (190/200/160/150ms) ignored the central tokens. | Replaced with `--mo-fast` / `--mo-popover` / `--mo-exit` where semantics match. |
| 3 | Medium | Reduced-motion global `animation-duration:1ms` + `both` fill could leave closing overlays at their final hidden keyframe in unusual ordering/shortcut cases. | Added `mo-noop` final-state keyframes and explicit `animation-name` overrides so open elements stay visible and closing overlays never park at a hidden state. |
| 4 | Low | `will-change` was permanent on `.sheet` and `.mo-popover`, keeping layers alive after settling. | Scoped hint to the opening sheet only; removed from popovers. Drag/settle code in `floating-video-player.css` and `miniplayer.css` already limits `will-change` to gestures. |
| 5 | Low | Toast/banner entries used unnecessary scale/pop combinations. | Removed the exit scales; kept small 8–12px translate + opacity, which reads as quiet clinical feedback. |
| 6 | Low | Webadmin has duplicated reduced-motion rules and several `transition: all ...` declarations (e.g. `styles.css:1710`), but no JS animation runtime. | Documented as follow-up for `@webadmin-landing` (owner of that file); no edits made here. |
| 7 | Info | Infinite decorative animations remain in legacy shared sheets (pulse-radar, `mring`, `mwave`, update overlay glow). Most have reduced-motion guards; they are visual identity accents, not new motion work. | Left intact to avoid unrelated redesign; track as P2. |

## 3. Changes made (this worker)

**`apps/student/src/design/motion.css` only**

- `--mo-sheet: 260ms → 220ms`; `--mo-exit: 130ms → 140ms`; `--mo-ease-spring` now a no-overshoot deceleration alias.
- All overlay enter/exit durations now reference `--mo-fast`, `--mo-popover`, `--mo-sheet`, or `--mo-exit`.
- Sheet exit stays at `opacity:1` and animates transform only; toast/banner exits drop scale.
- Removed unconditional `will-change` from `.sheet` and `.mo-popover`.
- Added explicit reduced-motion keyframe overrides (`mo-noop`, `mo-sheet-exit-instant`) so every animated element ends in a visible final state, plus the existing global duration/iteration/scroll reset and press-transform suppression.
- Comment updates clarify transform/opacity-only intent and token usage.

No screen, layout, token, or webadmin file was edited. No new CSS file was necessary.

## 4. Performance & accessibility considerations

- **Compositor-friendly**: entrances/exits use `translate3d`/`scale`/`opacity`; theme switch and press feedback cross-fade colour/border/fill only. No layout-affecting properties (`width`, `height`, `top`, `margin`) were introduced.
- **Layer hygiene**: `will-change` is now a short-lived hint; no permanent promotion for static overlays.
- **Unmount safety**: `usePresence(open, exitMs)` in `lib/motion.ts` keeps exiting nodes mounted just long enough and unmounts immediately under reduced-motion. `Sheet.tsx` drag is transform-only with `transition:none` while tracking the pointer.
- **Reduced motion**: global reset + explicit final-state keyframes guarantee content visibility, no looping decoration, instant scroll, and no press scaling. JS entrance/exit paths already honour the media query.
- **RTL/Persian**: motion is transform-based and direction-neutral; no physical offsets or text tracking introduced, so ds:ratchet physical/inline/hex/rgba/important counts are unchanged.
- **Focus**: animations do not move focus; `Sheet.tsx` continues to focus the dialog and restore the previous element on unmount.

## 5. Validation

Run from the workspace root (`apps/student` dependencies were installed with `npm.cmd --prefix apps/student ci --no-audit --no-fund` because this worktree had no `node_modules`).

- `npm.cmd --prefix apps/student run ds:ratchet` — **PASS**, unchanged baseline: `hex 138/138`, `rgba 200/200`, `important 83/83`, `inline 250/250`, `physical 29/29`. An intermediate draft briefly reached `important 85/83`; the extra `!important`s were removed before the final check.
- `npm.cmd --prefix apps/student run build` — **PASS**: `tsc -b && vite build && node scripts/check-nodemo.mjs`; 201 modules transformed, `✓ built in 4.93s`, `[check:nodemo] OK: 80 file(s) in dist, 0 demo/mock markers`.
- Static checks: verified every `animation`/`transition` in `motion.css` references either a `--mo-*` token or a documented one-off value; verified no new `!important`, `rgba`, hex, inline, or physical properties beyond the existing reduced-motion guard.
- Cross-app check: confirmed webadmin scripts use timers only (no WAAPI/animation libraries), so no JS-driven animation changes were needed outside student.

## 6. Follow-ups for other owners (not changed here)

1. `@webadmin-landing`: consolidate webadmin reduced-motion blocks and replace `transition: all` in `webadmin/src/styles.css` (e.g. line 1710) with explicit transform/opacity/colour transitions when touching that file.
2. `@frontend-reader`: existing reader local guard blocks already cover voice/ink/inserted-page keyframes; keep them when adjusting reader styles.
3. P2: consider retiring decorative infinite pulses (`ui.css` `pulse-radar`, `media.css` `mring`/`mwave`, update-overlay glow) in a dedicated future pass that has visual sign-off from design-lead.
