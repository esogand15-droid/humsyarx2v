# HumsYar Design System — Implementation Reference

**Status:** living reference for the code that ships today. Every value below was read from the repository, not from memory. Where `docs/design/DS_V2.md` disagrees with the code, **the code is authoritative** and the drift is called out explicitly in §11.

**Scope:** `apps/student` is the source implementation. `webadmin/src/tokens.css` is an environment adapter over the same token names. `apps/landing` uses its own token sheet and should follow the same semantic conventions. This document is owned by the Design System Architect; creative direction lives in `DESIGN_DIRECTION.md`, the page audit in `DESIGN_AUDIT.md`, and the motion inventory in `MOTION_AUDIT.md`.

---

## 1. Sources of truth and file ownership

| File | Owns | Rule |
|---|---|---|
| [`apps/student/src/design/tokens.css`](apps/student/src/design/tokens.css) | All raw colours, ramps, sizes, timings | The **only** file where hex/rgba literals are allowed; excluded from `ds:ratchet` |
| [`apps/student/src/design/base.css`](apps/student/src/design/base.css) | Font faces, reset, global RTL, focus, utility typography | Global, environment-neutral |
| [`apps/student/src/design/components.css`](apps/student/src/design/components.css) | `.ds-*` visual components | Tokens only — no hex, rgba, `!important`, inline style, or physical `left`/`right` |
| [`apps/student/src/design/components/index.tsx`](apps/student/src/design/components/index.tsx) | Thin React wrappers | Class assembly + ARIA only; no visual values |
| [`apps/student/src/design/ui.css`](apps/student/src/design/ui.css) | Legacy v1 component classes (`.btn`, `.notice`, reader, AI, exam) | Freeze debt; migrate screen by screen to `.ds-*` |
| [`apps/student/src/design/shell.css`](apps/student/src/design/shell.css) | App shell, tab bar aids, access states | DS-v2-clean helpers |
| [`apps/student/src/design/glass.css`](apps/student/src/design/glass.css) | Liquid-glass chrome | Reads `--lg-*` / `--hym-*` tokens only |
| [`apps/student/src/design/motion.css`](apps/student/src/design/motion.css) | Overlay enter/exit keyframes | Owned with the Motion specialist |
| [`webadmin/src/tokens.css`](webadmin/src/tokens.css) / [`webadmin/src/styles.css`](webadmin/src/styles.css) | Admin adapter + dense components | Same token names, darker and denser |
| [`apps/student/scripts/ds-ratchet.mjs`](apps/student/scripts/ds-ratchet.mjs) / [`apps/student/ratchet.json`](apps/student/ratchet.json) | Style-debt gate | Counts may only go down |

**Golden rule:** a component reads semantic or role tokens, never a primitive ramp and never a raw value. A raw value belongs in `tokens.css` and must be exposed as a token before use.

---

## 2. Token architecture

```
Layer 1  primitives    --hym-brand-*, --hym-cyan-*, --hym-slate-*, --hym-sky-*,
                       --hym-indigo-*, --hym-violet-*, --hym-emerald-*, --hym-green-*,
                       --hym-honey-*, --hym-rose-*, --hym-amber-*, --hym-success-*,
                       --hym-warning-*, --hym-danger-*
                       theme-agnostic; components must not read these directly
        ↓
Layer 2  semantics     --hym-bg-*, --hym-text-*, --hym-border-*, --hym-shadow-*,
                       --hym-surface-*, --hym-hairline*, --hym-elev-*, --hym-fs-*,
                       --hym-space-*, --hym-radius-*, --hym-duration-*, --hym-z-*
                       light in :root, dark overrides in html[data-theme="dark"] / html.dark
        ↓
Layer 2b roles         --hym-role-<role>-{solid,solid-hover,on-solid,subtle,
                       subtle-border,text}  (+ -vivid/-vivid-hover/-gradient for ai)
                       six-token contrast contract per product domain
        ↓
Layer 3  accent        --hym-accent, -hover, -on, -subtle, -border, -text
                       default = brand; re-pointed by [data-section="<role>"]
        ↓
Layer 4  environment   --hym-app-*, --hym-sidebar-w, --hym-rail-w, --hym-bp-*,
                       --hym-density, --hym-safe-*, --kb, --lg-*, --blur-*,
                       legacy aliases (--brand, --ink, --paper, --sh-*, --r-*, --space-*)
```

`var()` resolves where a custom property is **declared**, which is why `[data-section]` re-declares both the accent and the legacy `--brand*` aliases (`tokens.css:910–917`). Wrapping a screen in `<main data-section="qbank">` re-themes every `.ds-*` component inside it without touching each component.

### 2.1 Product roles

| `data-section` | Domain | Light `solid` | Light `text` on subtle | Dark `solid` / `on-solid` |
|---|---|---|---|---|
| `brand` (default) | Primary actions, links | `--hym-brand-600` | `--hym-brand-700` | `--hym-brand-600` / white |
| `resources` | Library, books, media | `--hym-indigo-600` | `--hym-indigo-700` | `--hym-indigo-400` / 950 |
| `qbank` | Question bank, exams | `--hym-violet-600` | `--hym-violet-700` | `--hym-violet-400` / 950 |
| `schedule` | Timetable, calendar | `--hym-amber-700` | `--hym-amber-800` | `--hym-amber-400` / 950 |
| `ai` | Assistant | `--hym-sky-700` | `--hym-sky-700` | `--hym-neon-400` / `--hym-cyan-950` |
| `grades` | Transcript, GPA | `--hym-emerald-700` | `--hym-emerald-700` | `--hym-emerald-400` / 950 |
| `money` | Subscription, payment | `--hym-green-700` | `--hym-green-800` | `--hym-green-400` / 950 |
| `notes` | Notes, annotations | `--hym-honey-700` | `--hym-honey-800` | `--hym-honey-400` / 950 |
| `danger` | Delete, errors, deadlines | `--hym-rose-600` | `--hym-rose-700` | `--hym-rose-400` / 950 |

Light steps 600→700 for amber, emerald and honey because white-on-600 fails AA. Dark roles follow the generic rule: solid 400, hover 300, on-solid 950, subtle 400 @16%, border 400 @32%, text 300. `--hym-role-ai-gradient` is decorative only — never place text on it. AI's `-vivid` pair is the old neon-cyan accent, for icons/bars/glow only.

### 2.2 Semantic colour contract

| Purpose | Token group | Light (`tokens.css:198–297`) | Dark (`tokens.css:303–403`) |
|---|---|---|---|
| Page / card / inset | `--hym-bg-page`, `--hym-bg-surface`, `--hym-bg-surface-inset` | `#F8FAFC`, `#FFFFFF`, `#F1F5F9` | `#0B0F19`, `#0F172A`, `#070B13` |
| Raised surface | `--hym-bg-surface-raised` | `#FFFFFF` | `#1E293B` |
| v2 canvas/card/raised/well | `--hym-surface-0/1/2/-sunken` | `#F3F5F8`, `#FFFFFF`, `#FFFFFF`, `#F1F5F9` | `#0B0F19`, `#0F172A`, `#1E293B`, `#070B13` |
| Text | `--hym-text-primary/secondary/muted/disabled` | `#0F172A`, `#334155`, `#56657A`, `#5E6C80` | `#F8FAFC`, `#CBD5E1`, `#94A3B8`, `#8091A7` |
| Borders | `--hym-border-default/subtle/strong` | slate @8% / @5%, `#CBD5E1` | cyan @12%, white @7%, cyan @28% |
| Hairlines | `--hym-hairline[-strong]` | slate @8% / @16% | slate-400 @14% / @26% |
| Primary action | `--hym-brand-default/hover/active` | `#2563EB`, `#1D4ED8`, `#1E40AF` | same royal blue (logo colour retained) |
| Feedback | `--hym-success-default`, `--hym-warning-default`, `--hym-danger-default`, `--hym-info-default` | `#059669`, `#D97706`, `#E11D48`, `#0284C7` | `#10B981`, `#F59E0B`, `#F43F5E`, `#06B6D4` |
| Focus | `--hym-border-focus`, `--hym-focus-ring`, `--hym-focus-ring-v2` | `#2563EB`, 3px @25%, 2px ring + 4px accent | `#38BDF8`, 3px @30%, same pattern |

Muted and disabled text were deliberately darkened in v2 so they clear AA on the inset surface (see `docs/design/DS_V2.md` §2). Feedback shades are always paired: `*-default` for icons/borders, `*-subtle` or `*-bg` for the tint, and the role `-text` token for text on that tint.

### 2.3 Webadmin adapter drift (intentional)

`webadmin/src/tokens.css` redefines the same names for a dense, always-dark console: page `#090f1f`, surface `#0c1527`, raised `#111c34`, brand `#4db8ff`, teal accent `#2fd6bd`, `radius-sm/md/lg` = 4/8/10px, `duration-fast/normal/slow` = 140/200/280ms, `btn-h-sm` = 34px, `app-max-width` = 1680px, `density: compact`. `webadmin/src/styles.css` additionally exposes short aliases `--c-bg`, `--c-surface*`, `--c-line*`, `--c-txt*`, `--c-acc*`. These are environment overrides, **not** a second palette: keep semantic names aligned and change values only in the adapter.

---

## 3. Typography

Font: self-hosted **Vazirmatn** (`base.css:7–21`, Arabic + Latin unicode ranges, `font-display: swap`), fallback `system-ui, Segoe UI, Tahoma, sans-serif`. Mono: `ui-monospace, SF Mono, Menlo, Consolas, monospace`.

### 3.1 v2 scale (`tokens.css:779–808`) — use these for new work

| Token | Size | Typical use |
|---|---|---|
| `--hym-fs-caption` | 12px | Persian copy floor; captions, hints, meta |
| `--hym-fs-small` | 13px | Secondary labels, badges |
| `--hym-fs-body` | 15px (14.5px with fine pointer ≥1024px) | Body copy |
| `--hym-fs-input` | 16px (14.5px fine-pointer desktop) | **All** inputs/textarea/select; iOS zoom guard |
| `--hym-fs-lead` | 16px | Lead paragraph, large buttons |
| `--hym-fs-h3` | 17px | Card / section title |
| `--hym-fs-h2` | 20px | Page section heading |
| `--hym-fs-h1` | 24px | Page title |
| `--hym-fs-display` | 30px | Hero / KPI display |

Line heights: `--hym-lh-tight` 1.4 (headings, controls), `--hym-lh-ui` 1.5, `--hym-lh-body` 1.8. Weights: 400/500/600/700/800.

### 3.2 Legacy utility classes (`base.css:151–195`) — migrating, not new standard

`.h1` 26px/800, `.h2` 19px/800, `.h3` 15.5px/700, `.lede` 14.5px, `.small` 12.5px, `.tiny` 11px, `.eyebrow` 11px/700. `.num` and `.ds-row__meta` use tabular numerals. Headings use `text-wrap: balance`, paragraphs `text-wrap: pretty`.

**Persian rules:** never `letter-spacing` (the `.eyebrow` exception was removed), never `text-transform: uppercase`, body line-height ≥1.6, never below 12px for Persian copy. `code`, `.mono` and IDs are `direction: ltr; unicode-bidi: embed` and may keep tracking.

---

## 4. Space, shape, elevation, layering

**Spacing (`tokens.css:152–165`):** 4px base — `--hym-space-0/1/2/3/4/5/6/8/10/12/16/20/24` = 0/4/8/12/16/20/24/32/40/48/64/80/96px. Composition aliases: `--hym-space-page` = 4 (24 desktop fine pointer), `--hym-space-section` = 6 (24), `--hym-space-stack` = 3 (12), `--hym-space-inline` = 2 (8).

> Legacy aliases `--space-1…--space-10` are **not** the same scale: `--space-2` = 6px and `--space-4` = 10px (`tokens.css:869–878`). Only use them in legacy v1 code; new code uses `--hym-space-*`.

**Radii (`tokens.css:167–173`, v2 at 766–768):**

| Set | sm | md | lg | xl | 2xl | pill |
|---|---|---|---|---|---|---|
| v1 `--hym-radius-*` | 6 | 10 | 14 | 20 | 28 | 999 |
| v2 control/card/sheet | 12 (`--hym-radius-control`) | 16 (`--hym-radius-card`) | 24 (`--hym-radius-sheet`) | — | — | 999 |
| webadmin adapter | 4 | 8 | 10 | 14 | 18 | 999 |

**Elevation:** v1 `--hym-shadow-sm/md/lg/xl` plus `--hym-glow-brand/cyan`. v2 `--hym-elev-0` (none), `-1` (hairline ring + two soft layers), `-2`, `-3`, `--hym-elev-nav` (bottom-edge bar). Light uses real depth on a grey canvas; dark separates by surface step and hairline, with shadows secondary. `--hym-hairline[-strong]` is the preferred divider; do not hand-roll shadows in screens.

**Glass:** `--glass-bg/blur/border` (v1), `--blur-sm/md/lg` = 8/16/24px (with saturation), and `--lg-tint[-strong/-card/-sunken]`, `--lg-blur[-subtle]`, `--lg-edge[-strong]`, `--lg-spec`, `--lg-shadow[-card]`, `--lg-lens[-rim]`, `--lg-radius-bar: 30px`, `--lg-spring` (`tokens.css:1000–1055`). The ambient canvas is one gradient painted on `.app-shell` via `--hym-canvas-bg`; inner layers stay transparent (`glass.css:8–21`).

**Z-index (`tokens.css:183–190`):** base 0, sticky 10, nav 20, sheet 30, toast 40, overlay 50, modal 60. Overlays compute from these (e.g. `.ds-update` uses `calc(var(--hym-z-toast) + 10)`).

**Environment/layout (`tokens.css:935–970`):** sidebar 256px, rail 72px, floating rail 64px, header 58–60px, content max 1280px, tab bar 64px; breakpoints 767 / 768–1023 / ≥1024; `--hym-safe-top/bottom`; `--kb` updated from `visualViewport`. `[data-density="compact"]` reduces page padding and large radii.

---

## 5. Motion

Two token families coexist; both are legitimate:

| Family | Tokens | Use |
|---|---|---|
| DS durations (`tokens.css:175–181`) | `--hym-duration-fast` 150ms, `-normal` 220ms, `-slow` 340ms; `--hym-ease-default` `cubic-bezier(.32,.72,0,1)`, `--hym-ease-out`, `--hym-ease-spring` | Control hover/focus/transform, component transitions |
| Motion system (`motion.css:8–21`) | `--mo-fast` 120ms, `--mo-popover` 200ms, `--mo-sheet` 260ms, `--mo-exit` 130ms, `--mo-stagger-step` 30ms; `--mo-ease-out/in/spring`, `--mo-press-scale` .97 | Overlays: sheet, toast, banner, popover, rows, press feedback |
| Glass spring (`tokens.css:1024`) | `--lg-spring` `cubic-bezier(.34,1.32,.64,1)` | Liquid-glass lens movement only |

Only `transform` and `opacity` animate in overlays; use `translate3d` and `will-change` sparingly. Every overlay has an exit driven by `data-state="closing"` (`lib/motion.ts`). `touch-action: manipulation` removes the 300ms tap delay. `prefers-reduced-motion` is guarded globally in `base.css:231–237` and in detail in `motion.css:241–269`: overlays jump to their final state so content is never hidden. Theme switching fades a short allowlist of surfaces (`motion.css:218–236`). See `MOTION_AUDIT.md` for the inventory; coordinate changes with the Motion specialist rather than editing `motion.css` here.

---

## 6. Component standards (`.ds-*`)

All visuals are in `components.css`; React wrappers only assemble classes and ARIA. Every component reads `--hym-accent-*` plus semantic tokens, so `data-section` re-themes it. Base contract: 44px minimum control height on touch (`--hym-control-h-md`), `text-align: start`, logical insets, visible `:focus-visible`, distinct disabled state, no raw values.

| Component | CSS / wrapper | Variants & state contract |
|---|---|---|
| Button | `.ds-btn` / `<DsButton>` | `primary` (default), `secondary`, `ghost`, `danger`; `sm/md/lg`, `block`, `icon`. Disabled (`:disabled` or `aria-disabled="true"`) = sunken well + disabled ink + dashed hairline + no shadow. Loading = `aria-busy="true"` + `.ds-btn__spin` |
| Chip | `.ds-chip` / `<DsChip>` | Pill, `aria-pressed` / `aria-selected` for selected; coarse pointer raises to 44px |
| Segmented | `.ds-seg` / `<DsSegmented>` | `role="tablist"` + `tab`, `aria-selected`; `--block`; sliding glass lens measured in JS with RTL-aware x (`components/index.tsx:58–62`) |
| Card | `.ds-card` / `<DsCard>` | Levels `flat`, default, `raised`, `float`, `sunken`, `accent`; `flush`, `interactive`; parts `__title`, `__sub` |
| List row | `.ds-list` > `.ds-row` | `__icon`, `__body`, `__title`, `__sub`, `__meta`, `__chev`; chevron mirrors in RTL; 56px min height |
| Field / input / search | `.ds-field`, `.ds-input`, `.ds-search` / `<DsInput>` | `__label`, `__hint`, `__error`; `aria-invalid`, `aria-describedby`, `--ltr` for codes; inputs never below `--hym-fs-input` |
| Badge | `.ds-badge` / `<DsBadge>` | `neutral`, `accent`, `solid`, `danger`, `success`, `warning`, `count` |
| Empty | `.ds-empty` / `<DsEmpty>` | `__icon` (aria-hidden), `__title`, `__body`, `__action` |
| Skeleton | `.ds-skel` / `<DsSkeleton>` | `text/title/row/card/circle`; shimmer reverses in RTL; no animation under reduced motion |
| Tab bar | `.ds-tabbar` > `__item` > `__icon` | Opaque by default; `--blur` with `@supports` fallback; safe-area insets; `aria-current="page"` |
| Notice **(new, additive)** | `.ds-notice` / `<DsNotice>` | `tone` = `info` (default), `success`, `warning`, `danger`; optional `title`; inline status feedback, not a toast |
| Route / SW / crash states | `.ds-route-fallback`, `.ds-sw-banner`, `.ds-update`, `.ds-updated-toast`, `.ds-crash` | Full-page feedback with the same tokens; SW banner wraps on narrow phones |

**Usage rules:** set `data-section` on the screen root, not on each component. State is expressed with ARIA attributes (`aria-pressed`, `aria-selected`, `aria-current`, `aria-invalid`, `aria-busy`, `aria-disabled`), never with colour alone. Prefer the DS wrapper over hand-rolled markup. When migrating a v1 class, swap one screen at a time and visually diff it; do not delete v1 classes globally.

---

## 7. RTL and direction rules

- `body { direction: rtl }` in `base.css`; do not override direction on containers of Persian copy.
- **Logical properties only:** `padding-inline`, `margin-inline-start/end`, `inset-inline-*`, `padding-block`, `border-block-start`, `border-inline-end`, `text-align: start`. Physical `left/right` counts toward the ratchet.
- Icons whose meaning is directional are mirrored with `:dir(rtl) … { transform: scaleX(-1) }` — see `.ds-row__chev` (`components.css:226`). Directional progress uses `transform-origin: right center` with an explicit `:dir(ltr)` override (`components.css:550–554`).
- `.ds-input--ltr`, `code` and `.mono` are the only LTR islands; use `dir="auto"` for user-generated mixed text.
- Segmented lens measurement and skeleton shimmer already branch on computed direction; do not reimplement them per screen.
- Safe areas and the bottom tab bar inset use `env(safe-area-inset-*)`; content gets bottom padding equal to tab-bar height + safe inset so nothing hides behind the dock.
- Breakpoints: <768 mobile (floating tab dock, edge-to-edge appbar), 768–1023 tablet rail, ≥1024 desktop sidebar + floating header. WCAG reflow target 320px with no horizontal scroll (`.main-stage { overflow-x: clip }`).

---

## 8. Accessibility notes

- **Focus:** global `:focus-visible` outline of 2px `--hym-brand-default` with 2px offset; `.ds-*` components use accent-coloured rings (buttons use a two-step ring via box-shadow). Never `outline: none` without a replacement. Skip link and `#main-content` focus target are in `base.css:102–123`. Minimum touch target 44px, enforced on touch/coarse pointers in `shell.css:118–138`.
- **Contrast:** role tables were tuned for ≥4.5:1 on both themes; muted/disabled text was darkened for the inset surface. Check new pairs in `apps/student/ds-preview.html` (live ratio pills) in light and dark.
- **Semantics:** buttons for actions, links for navigation; tablist roles for segmented control; `aria-busy` for loading; `aria-invalid` + `aria-describedby` for fields; decorative icons `aria-hidden="true"`; empty-state icon hidden from AT.
- **Motion:** all animation stops or shortens under `prefers-reduced-motion`; overlays land in their final state. `prefers-reduced-transparency` collapses glass/blur tokens (`base.css:239–244`, `tokens.css:988–998`).
- **Screen readers:** `.sr-only` available; Persian text needs no `lang` override beyond the document's, but mixed Latin codes should carry `dir="ltr"` / `lang` where possible.
- **Never** encode state in colour alone; pair it with icon, label, border style or ARIA.

---

## 9. Adding to the system (safe extension checklist)

1. Put the raw value in `tokens.css` only if no existing token expresses it; prefer an existing token.
2. Add the CSS to `components.css` under `.ds-<name>` with BEM-ish `__part` and `--modifier` names; tokens only, logical properties only.
3. If React is needed, add a thin wrapper in `components/index.tsx` – no style objects, no inline values.
4. Add all interaction states: hover, active, focus-visible, disabled, loading, error, plus reduced-motion and RTL behaviour.
5. Document the component in §6 and in `apps/student/ds-preview.html` if it is user-visible.
6. Run `npm --prefix apps/student run ds:ratchet` and `npm --prefix apps/student run build`; counts must not rise.

---

## 10. Verification commands

```
npm --prefix apps/student run ds:ratchet
npm --prefix apps/student run build
npm --prefix webadmin run build
```

Ratchet caps at last measurement: hex 138/138, rgba 200/200, important 83/83, inline 250/250, physical 29/29 (current/baseline). `ds:ratchet -- --files` locates debt. The scanner strips block comments and skips `design/tokens.css`; only lower the caps with `--update`.

---

## 11. Known debt / drift log

| Item | Reality | Guidance |
|---|---|---|
| `docs/design/DS_V2.md:57` control heights | Documents 36/44/52; `tokens.css:770–772` actually defines 44/44/52 | Trust the token file. 36px is below the 44px touch minimum and must not be reintroduced on touch |
| Legacy `--space-2/4` | 6px/10px vs the 4px `--hym-space-*` scale | New code uses `--hym-space-*`; keep legacy names only in migrated v1 code |
| `base.css` `.h1/.h2/.h3` vs `--hym-fs-*` | Utility classes predate the v2 scale and have different sizes | Prefer `--hym-fs-*` tokens in new work; migrate `.h*` sites gradually |
| `--hym-accent-default/active/muted` | v1 cyan semantics; name collides conceptually with v2 accent | Deprecated; use `--hym-role-ai-*` and `--hym-accent-*` |
| `!important` in `base.css` / `motion.css` | Existing reduced-motion + `[hidden]` guards | Pre-existing debt; do not add more. Motion specialist owns reductions |
| Webadmin `--c-*` aliases | Short names duplicate semantic tokens | Adapter-only; never copy into student components |

This log is maintenance-facing: it records contradictions so implementers do not copy stale documentation. Updates to the visual direction should go to `DESIGN_DIRECTION.md`; updates to measured implementation facts belong here.
