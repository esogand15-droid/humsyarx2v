# HamsYar Design Direction

**Status:** Canonical direction for all HamsYar surfaces — student PWA, public landing, webadmin, and Telegram mini-app.
**Authority:** This document is the final arbiter for design consistency in this swarm. Where a page, a legacy stylesheet, or an older design note disagrees with this file, this file wins. Implementation mechanics live in `DESIGN_SYSTEM.md`; findings live in `DESIGN_AUDIT.md`; this file defines **intent, limits, and judgement calls**.

---

## 0. The idea in one sentence

HamsYar is a calm, evidence-led clinical learning environment: **obsidian navy depth, a single royal-blue line of action, restrained cyan intelligence, and Persian typography that is never decorative**. The product should feel like a well-instrumented clinic, not a gaming dashboard or a consumer feed.

We are improving an existing identity, **not replacing it**. Vazirmatn, navy/teal, glass chrome, rounded cards, the DS v2 token architecture, and RTL-first composition are retained. The mature version removes noise, makes hierarchy obvious, and makes every state legible.

### The four principles

1. **Clinical legibility before delight.** A student under exam stress must parse a page in one glance. Contrast, line length, and state clarity outrank visual novelty.
2. **One language across four surfaces.** Student, landing, admin, and mini-app vary in density and chrome, but the same roles, type scale, radii family, icon grammar, and interaction logic apply.
3. **Colour carries meaning, never mood alone.** A hue must map to a role (action / AI / exam / finance / danger). Decorative colour is limited, low-saturation, and never the only signal.
4. **Motion confirms, never performs.** Motion explains cause and effect (opened, moved, selected, saved) and disappears instantly under reduced-motion.

---

## 1. Sources of truth

| Need | Source |
|---|---|
| Design intent and consistency rulings | this file |
| Token and component mechanics | `docs/design/DS_V2.md`, `DESIGN_SYSTEM.md`, `apps/student/src/design/tokens.css` |
| Student PWA implementation | `apps/student/src/design/*` |
| Landing implementation | `apps/landing/src/styles/tokens.css`, `apps/landing/src/landing/landing.css` |
| Admin implementation | `webadmin/src/tokens.css`, `webadmin/src/styles.css` |
| Mini-app implementation | `apps/landing/src/styles/tokens.css` (adapter) |
| Regression / style-debt gate | `npm run ds:ratchet` in `apps/student` |

**Rule:** no new raw hex, `rgba()`, `!important`, inline `style={{…}}`, or physical `left`/`right` properties outside token files. Use the existing `--hym-*` / `--lg-*` / `--ds-*` layers and logical properties. Do not add a new palette "because this screen feels different."

---

## 2. Typography

### Family and loading

- **Vazirmatn only** for all Persian and UI copy, self-hosted in two unicode ranges (Arabic and Latin). `font-display: swap`. No new font family, no CDN font.
- Mono (`ui-monospace, SF Mono, Menlo, Consolas`) is restricted to codes, IDs, timestamps, and literal Latin strings. Do not use it for headings or Persian body copy.
- Icons are stroke-based, 1.7–1.8 stroke width, `currentColor`, no fill. Do not mix filled and outlined icon sets in one view. **No emoji as UI icons or affordances in new or edited work**; use the existing SVG icon set. Legacy emoji is debt to remove incrementally, not a reason for a one-shot rewrite.
- Status badges that must distinguish categories rely on shape/text or a tokenized icon, never an emoji face whose rendering differs by platform.

### Scale (student / shared reference)

| Role | Token | Size | Line-height | Use |
|---|---|---|---|---|
| Caption | `--hym-fs-caption` | 12px | 1.4–1.5 | Meta, timestamps, secondary labels |
| Small | `--hym-fs-small` | 13px | 1.5 | Supporting copy, dense rows |
| Body | `--hym-fs-body` | 15px (14.5px fine-pointer desktop) | ≥1.7 | Default UI and reading copy |
| Input | `--hym-fs-input` | 16px on touch (14.5px fine-pointer desktop) | 1.5 | All inputs/textarea/select — **never smaller** |
| H3 | `--hym-fs-h3` | 17px | 1.4 | Card and section titles |
| H2 | `--hym-fs-h2` | 20px | 1.4 | Page sections |
| H1 | `--hym-fs-h1` | 24px | 1.4 | Page title |
| Display | `--hym-fs-display` | 30px | 1.3 | Landing hero only; use `clamp()` there |

Admin is deliberately denser (page 19 / section 15 / body 12.5 / meta 10.5, line-height 1.75). That is an **environment density override**, not a licence for arbitrary sizes. Mini-app keeps the shared scale with a 23px page title.

### Persian typography rules (non-negotiable)

- No `letter-spacing` on Persian text. No `text-transform`. No uppercase treatment. Tracking is allowed only on Latin codes / monospace.
- Body line-height ≥1.6; the student reader is 1.8+. 12px is the absolute floor for Persian copy.
- Headings use `text-wrap: balance`; paragraphs use `text-wrap: pretty`. Avoid orphan words.
- Numerals use tabular figures (`font-variant-numeric: tabular-nums`) in stats, timers, grades, prices, and tables.
- Weight is a hierarchy tool: 400 reading, 500/600 UI emphasis, 700 headings/actions, 800 display only. Do not stack heavy weight with saturated colour on the same line.
- Mixed Persian/Latin: wrap LTR fragments with `direction: ltr; unicode-bidi: embed` so punctuation and digits do not jump.

---

## 3. Colour semantics

### 3.1 Roles, not swatches

Components read `--hym-accent-*` (the Layer 3 accent) plus semantic surface/text tokens. A screen declares its role once via `data-section`; the subtree re-themes. Never hard-code a role colour in a component.

| Role | `data-section` | Meaning | Where it appears |
|---|---|---|---|
| Brand | `brand` (default) | Primary action, navigation, links | Global chrome, primary CTAs |
| Resources | `resources` | Library, books, video | Library / reader collections |
| Question bank | `qbank` | Exams, questions | Exam and qbank screens |
| Schedule | `schedule` | Timetable, deadlines | Schedule, date pills |
| AI | `ai` | Assistant, generation | AI chat, reader assistant |
| Grades | `grades` | Results, GPA, success | Grades / results |
| Money | `money` | Subscription, billing | Account, plans, payment |
| Notes | `notes` | Notes, annotations | Reader notes |
| Danger | `danger` | Destructive, errors | Confirmations, validation |

**Mapping is semantic, not decorative.** "Green" means success/money, "amber" means schedule/warning, "violet" means exam — a violet billing card is wrong even if it looks attractive.

### 3.2 Palette identity

- **Canvas:** clinical slate in light (`--hym-surface-0`), obsidian navy in dark (`--hym-surface-0`). The canvas is the only place ambient radial gradients are painted (`.app-shell`), once per page.
- **Brand:** royal blue `--hym-brand-600` for primary action in both themes. This is the logo colour; it does not change to indigo to "fit" admin or mini-app.
- **Accent:** cyan/aqua is the intelligence accent. In light: sky-700 text / sky-600 vivid. In dark: neon-400 vivid, cyan-950 on-solid. Glow is a **decorative halo**, never text or a sole state indicator.
- **Feedback:** success = emerald/green, warning = amber/honey, danger = rose/crimson, info = cyan/sky. Feedback always ships with an icon and a text label in addition to colour.
- **Admin / mini-app:** may adapt values for density and WebView, but must keep the royal-blue + cyan + navy relationship. Do not introduce a new indigo brand identity.

### 3.3 Contrast rules

- All body text ≥4.5:1 against its actual surface; large text ≥3:1. Non-text UI boundaries ≥3:1.
- Text on a role solid uses `--hym-role-*-on-solid` (the token was chosen to pass, e.g. amber-700 and emerald-700 in light). Text on a tinted card uses `--hym-role-*-text`, never the solid.
- Disabled text may be lower contrast **only when** the control also looks disabled (sunken well, dashed border, no shadow) and cannot be activated.
- Verify contrast in both themes with the DS preview; a red ratio pill is a blocker, not a note.

---

## 4. Spacing, layout and surfaces

### 4.1 Spacing

- 4px base scale (`--hym-space-1…24`). Semantic aliases: page = 16 (24 on fine-pointer desktop), section = 24, stack = 12, inline = 8.
- Admin may use 6/10 half-steps already in its scale; keep them as **admin-only** density tokens.
- Use consistent rhythm: 8px inside a control, 12px between related items, 16px inside a card, 24px between cards/sections. Never fill space with arbitrary margins to "make it look balanced."
- Control heights: 44px minimum touch target everywhere; 52px for primary hero CTAs. Desktop fine-pointer may use 36px variants only for secondary controls.

### 4.2 Shape

- Control radius 12px, card 16px, sheet/modal 24px, pill 999px. Legacy v1 radii remain as aliases; new work uses the v2 names.
- Admin's tighter 8/10/12/14 scale is acceptable for data tables and panels; do not make student cards admin-sharp, nor admin tables student-round.
- Reader "paper" is intentionally a separate object: 4px radius, page texture, max-width ~520–640px. Do not glass-ify the reading surface.

### 4.3 Surface hierarchy

1. **Canvas (0):** `--hym-surface-0`, one ambient gradient on `.app-shell`.
2. **Card (1):** `--hym-surface-1` / `--lg-tint-card`, hairline + soft two-layer elevation. This is the default container.
3. **Raised (2):** sheets, popovers, sticky bars, mini-player, tab bar. Stronger tint, crisp edge, visible shadow.
4. **Sunken:** inputs, wells, tracks, segmented wells. Recedes; never the same value as a card.
5. **Glass chrome:** navigation bars, rails, docks, banners. Frosted `--lg-*` tints with blur; the **page content behind glass stays readable**.

Rules:
- Glass is for **chrome**, not for long-form content, forms, tables, or the reader page. One ambient canvas + selective chrome glass is the mature look; stacking translucent cards produces mud, contrast loss, and repaint cost.
- Elevation communicates containment and order, not decoration. Do not put a shadow on every chip.
- Under `prefers-reduced-transparency` / `prefers-contrast: more` / no `backdrop-filter` support, glass falls back to opaque `--hym-bg-surface-raised`. This is a requirement, not an enhancement.
- Dark mode separates surfaces by surface step + hairline; shadows are secondary. Light mode uses a neutral canvas + hairline + genuinely soft shadow.

---

## 5. Motion & interaction

### Timing

| Event | Duration | Easing |
|---|---|---|
| Press / hover feedback | 120–150ms | `--hym-ease-out` |
| Popover, chip, tab | 180–200ms | `--hym-ease-out` |
| Sheet, banner, toast enter | 180–220ms (sheet canonical: 220ms) | `--mo-ease-out` |
| Exit | ~65% of enter (130–200ms) | `--mo-ease-in` |
| Stagger | 30ms per row, max ~8 rows | — |

### Philosophy

- Only `transform` and `opacity` animate (with rare, short colour transitions on hover). No layout-triggering animation of `width`, `top`, `height`, or `box-shadow`.
- Every overlay needs **both** enter and exit. Nothing disappears abruptly and nothing loops forever except a genuinely live status indicator.
- A single effect per view: entrance **or** stagger **or** lens movement. If everything moves, nothing communicates.
- Press feedback is a small scale (~0.96–0.97). No bouncy overshoot on data, forms, or medical content.
- `prefers-reduced-motion: reduce` neutralises all of it and puts elements in their final state — content must never remain hidden.
- Focus is never removed without replacement. `:focus-visible` uses `--hym-focus-ring-v2` / the two-stop ring; the tab bar and reader docks keep visible keyboard focus.

---

## 6. RTL and responsive behaviour

- HTML is `dir="rtl"`, `lang="fa"`; `direction: rtl` on `body`. All spacing and positioning use logical properties: `inset-inline-*`, `margin/padding-inline-*`, `border-inline-*`, `text-align: start`.
- **Never** mirror an entire layout with `transform: scaleX(-1)`; mirror only directional glyphs (a chevron) or a genuinely directional control (switch travel).
- Icons precede labels in the reading direction; chevrons point toward the action's destination in RTL (forward = left).
- Respect safe areas: `env(safe-area-inset-bottom)` for tab bars, sheets, toasts, and bottom action bars; use `dvh` over `vh` for full-height views.
- Breakpoints: mobile <768, tablet 768–1023, desktop ≥1024 (student also uses `@container app-frame` at 760/1000). Design to the frame, not the viewport alone.
- Mobile: one column, thumb-reachable primary actions, horizontal scroll only for tab strips and filter chips. No horizontal page scroll at 360–430px.
- Tablet: rail or two-column dashboard; reader expands, sidebar becomes icons with labels where space allows.
- Desktop: sidebar (+ max content width 1280 for student, 1680 for admin), floating glass header, dense but breathable tables.
- Keyboard soft height (`--kb`) and virtual keyboard must not cover an input or the active CTA.

---

## 7. Component grammar

Every new component must speak this language:

| Component | Required states |
|---|---|
| Button | default, hover, focus-visible, active/press, disabled (visibly sunken), loading (`aria-busy` + spinner) |
| Input | label, hint, placeholder, focus, error (`aria-invalid` + connected text), disabled, LTR variant for codes |
| Chip / tab | unselected, selected (`aria-pressed`/`aria-selected`), hover, focus, disabled |
| Card | flat / default / raised / sunken / accent; interactive variant needs hover, focus, press |
| Row | title, supporting meta, trailing value/chevron, hover, focus, danger variant |
| Empty state | icon, clear title, one explanatory sentence, one primary next action — never a blank box |
| Loading | skeleton matching the final shape; no indefinite bare spinner for content areas |
| Error / locked | reason in plain Persian, what to do next, retry where meaningful (never color alone) |
| Sheet / modal | scrim, grip/header, close, focus containment, Escape, enter + exit, safe area |
| Toast | short Persian sentence, appropriate tone, auto-dismiss, never the sole record of an error |

**One primary action per view.** Repeated primary buttons flatten hierarchy; secondary actions use ghost/outline/text styles and never compete with the brand fill.

---

## 8. Environment-specific character

- **Student PWA:** the fullest expression — glass chrome, role accents, reader docks, tab bar. Comfortable density, forgiving touch targets, generous reading rhythm.
- **Landing:** Trust & Authority → Proof → Capability → single clear CTA. Minimal, grid-led, restrained glow; the hero may be the one display-type moment. No app-dashboard chrome on the marketing page.
- **Webadmin:** command-centre density. Dark navy, compact scale, information tables, filters, bulk actions. Same blue/cyan/feedback semantics; less glass, no decorative gradients on data views. Legibility of numbers and status is the priority.
- **Telegram mini-app:** dark-first, ≤500px, mobile-only, safe-area aware. Same symbols and order of actions as the PWA; simplified chrome, no desktop patterns. If a flow exists in both, the labels and step order must match.

---

## 9. Accessibility baseline

- WCAG AA text contrast in both themes; visible focus ring on every interactive element; skip link to main content; one `h1` per page; semantic landmarks.
- Forms: label connected to control, errors connected with `aria-describedby`, `role="alert"` where appropriate, focus moved sensibly after validation.
- Targets ≥44px on touch; touch-action manipulation; no hover-only affordances on coarse pointers.
- Respect `prefers-reduced-motion`, `prefers-reduced-transparency`, and `prefers-contrast: more`.
- Status is never communicated by colour alone: pair with icon + text (and `aria-live` where time-sensitive).
- Numbers, dates, and prices are readable without ambiguity; use tabular numerals and unambiguous Persian labels.

---

## 10. Explicit anti-patterns (reject in review)

1. **New palettes per screen.** A violet subscription page, an indigo admin brand, or a green "special" exam card.
2. **Glass everywhere.** Translucent cards stacked on translucent sections on a gradient canvas; unreadable text "for depth."
3. **Raw values outside tokens.** Hex, rgba, `!important`, inline `style={{…}}`, arbitrary margins, physical `left`/`right` / `text-align: left|right`.
4. **Persian tracking or uppercase.** Letter-spacing and `text-transform` on Persian copy; 11px body text; line-height <1.6.
5. **Shrinking inputs below 16px on touch** (iOS zoom) or using placeholder text as the only label.
6. **Colour-only state.** Red/green dots without text or icon; a glow that is the sole "AI" or "live" cue.
7. **Decorative motion.** Looping pulses on static content, staggered lists on every render, bouncy spring on exams/payments, animation of layout properties.
8. **Invisible affordances.** `outline: none` without a replacement; hover-only menus; icon-only destructive actions without accessible names.
9. **Multiple primary CTAs** or a ghost button that looks like a link; nested cards that create false hierarchy.
10. **Broken RTL.** Mirrored whole layouts, `left/right` properties, LTR chevrons, left-aligned mixed strings, no safe-area handling.
11. **Horizontal page scroll** on mobile, or hiding content behind a fixed bar without padding compensation.
12. **Generic empty/error states** — "_null_", "خطا", a bare spinner, or an empty grey rectangle where guidance is needed.
13. ** inventing functionality** for visual balance: fake badges, non-existent filters, decorative controls that do nothing.
14. **Chart colour as identity.** Using `--hym-chart-*` for UI chrome or using role colours to encode unrelated data series.

---

## 11. Decision protocol for this swarm

- If a screen needs a colour that has no role: first ask whether an existing role covers the meaning. If not, use a neutral surface with an icon; **do not add a role**.
- If a layout needs a new component: compose it from `.ds-*` primitives and add a small additive style under `design/`; document it in `DESIGN_SYSTEM.md`, not in screens.
- If visual QA disagrees with the audit: file the disagreement to the board with the exact token/rule invoked; this direction is the tie-breaker.
- Any change that raises `ds:ratchet` counts is rejected unless it is in `tokens.css` and approved as a deliberate token addition.
- Verify every behavioural visual change in **both themes** and at **mobile + desktop**; admin additionally at dense table widths, mini-app at 360px.

---

## 12. One-line checklist before calling a screen done

> Vazirmatn, logical properties, 44px targets, role accent, token-only colour, one primary action, visible focus, real empty/error/loading states, no gratuitous motion, readable in both themes at 360px and desktop, `ds:ratchet` unchanged.

---

*Grounded in the existing repository: `docs/design/DS_V2.md`, `docs/UIPRO-DESIGN-DIRECTION.md`, `apps/student/src/design/{tokens,base,shell,glass,motion}.css`, `apps/landing/src/styles/tokens.css`, `webadmin/src/tokens.css` and `webadmin/src/styles.css`. No application source was modified by this document.*
