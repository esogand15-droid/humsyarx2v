# DESIGN_AUDIT.md — HumsYar UI/UX Design Audit

Status: complete · Date: 2026-11-29 · Auditor: UX audit swarm (`ux-auditor` + helpers)
Scope: `apps/student` (React + TS PWA), `apps/landing` (React), `webadmin` (React), plus shared design tokens, stylesheets and design documentation.
Method: static source review of routes, screens/pages, shared components, stylesheets and design docs, cross-checked against `docs/audit/VISUAL_AUDIT_V2.md` (868 device/theme screenshots) and `DESIGN_DIRECTION.md`. This is a **code-level design audit**, not a fresh screenshot pass; visual claims marked "V2" are inherited from that recorded visual review and are re-verified against current source where the code has since changed.
Constraint: evolve the existing Persian RTL clinical-glass identity; no unrelated redesign, no new functionality. No application source files were modified by this audit.

---

## 1. Executive summary

The product has a coherent identity on paper — Vazirmatn Persian type, a deep navy/cyan clinical palette, glass on navigation chrome only, calm card-based dashboards — and a mature design-system v2 layer (`tokens.css`, `components.css`, `Ds*` wrappers, ratchet gate). Three application surfaces share token *names* but not token *values*, and the screens only partially consume the v2 system: legacy v1 classes, raw values and duplicated local patterns remain widespread.

The highest-value problems are not missing features; they are **consistency and legibility** problems: (a) design-token drift between student, landing and webadmin; (b) desktop/tablet layouts that are essentially stretched phone layouts with 10–12px type; (c) mixed numeral systems and raw identifiers in Persian copy; (d) interaction states (loading/error/empty/disabled/focus) implemented in four or five different ways; and (e) a small number of screens where the primary action is not the most visually prominent element.

Several P0 issues recorded in `docs/audit/VISUAL_AUDIT_V2.md` have since been fixed in code (see §2). This audit treats them as **resolved** and focuses recommendations on what is still open.

### Priority snapshot

| Priority | Theme | Where |
|---|---|---|
| P0 | Token drift: three apps define the same token names with different values | student `tokens.css`, landing `tokens.css`, webadmin `tokens.css` |
| P0 | Desktop/tablet = phone layout at 10–12px; no responsive composition | student screens broadly; webadmin dense pages |
| P0 | Mixed numerals / ISO dates / raw snake_case IDs in Persian UI | schedule, library, grades, subscription, tickets |
| P1 | Loading/error/empty/disabled/focus states inconsistent or absent | all three apps |
| P1 | Legacy v1 component layer coexists with `Ds*` system | student screens |
| P1 | Webadmin uses emoji as navigation icons; no SVG family parity | webadmin `app.jsx` |
| P1 | Landing and student wordmark/product/assistant names inconsistent | landing, student, webadmin |
| P2 | Touch targets below 44px and inputs below 16px remain in dense tools | reader, exam setup, webadmin tables |

---

## 2. Resolution status of the previous visual audit (V2)

`docs/audit/VISUAL_AUDIT_V2.md` recorded 68 findings (5 P0, 33 P1, 30 P2). The following are **verified fixed in current source** and are not re-recommended:

| V2 ID | Issue | Current evidence |
|---|---|---|
| G1 / LG1 / AI1 / SB2 | Fixed iOS install bottom sheet covering chat composer, login footer and pay button | `apps/student/src/components/InstallPrompt.tsx:1-9,110-147` — inline, opaque `ds-card`, home-only, persisted dismissal, never in standalone |
| NF1 | 404 screen exposed build-phase developer notes and had no back action | `apps/student/src/screens/NotFoundScreen.tsx:6-32` — Persian copy, back + home actions |
| TK2 | No deep-linkable ticket detail route | `apps/student/src/App.tsx:139-144,255-256` — `/tickets/:id` route and legacy redirect present |
| SY1 / ST1 | `/system` and `/states` dev galleries shipped in production | `apps/student/src/App.tsx:52-60,147,209-214` — DEV-only routes and chunks |
| D2 / G6 (partial) | Muted text contrast 3.75:1 | `docs/design/DS_V2.md:86-88` — light muted #56657A (5.7:1), dark #94A3B8 (7.5:1) |
| G7 (partial) | Inputs under 16px on touch | `docs/design/DS_V2.md:90` — `:where(input,textarea,select){font-size:var(--hym-fs-input)}` global rule |

Still open from V2 and folded into this audit: landing hero overflow (L1), theme-awareness of pre-auth screens (G2), bottom-nav ghosting (G3), flat light theme (G4), name chaos (G5), Latin digits (G8), schedule dates/tabs/counts (S1–S4), reader toolbar (R1), media error state (M1), exam primary-button affordance (E1/ES2), BiDi isolation (LBK1/TK1), and the desktop/tablet density problem (D1/PD1/ES3).

---

## 3. Design identity baseline (what must be preserved)

From `DESIGN_DIRECTION.md` (design-lead ruling, board #24/#26), `docs/WEBAPP_DESIGN_V5.md`, `docs/UIPRO-DESIGN-DIRECTION.md`, `docs/design/DS_V2.md` and observed code:

- **Language/direction:** Persian-first, `dir="rtl"`, logical CSS properties (`inset-inline-*`, `margin-inline-*`, `text-align: start`).
- **Type:** Vazirmatn self-hosted; body 15–16px, line-height ≥1.6 for Persian; caption ≥12px; no letter-spacing or uppercase on Persian text.
- **Colour:** royal blue primary (`--hym-brand-*`), cyan/teal AI accent (`--hym-role-ai-*`, `--hym-neon-400`), obsidian/slate neutral ramp, semantic status ramps; role tints limited to icon tiles, not card borders/backgrounds.
- **Surfaces:** glass only on navigation chrome (appbar, tab bar, desktop header, sidebar); cards and sheets matte; hairlines and restrained elevation.
- **Shape/motion:** control 10–12px radius, card 14–16px, sheet 20–24px; transform/opacity only, 120–220ms, reduced-motion honoured; one purposeful motion per view.
- **Accessibility:** 44px touch targets, 16px inputs on touch, visible focus ring, AA contrast, one `h1` per view, no colour-only states.
- **Anti-patterns:** no emoji in student UI, no invented functionality, no raw identifiers/jargon, no neon dashboards, no decorative infinite loops.

---

## 4. Page and component inventory

### 4.1 Student PWA routes (`apps/student/src/App.tsx`)

| Route | Screen | Source | Notes |
|---|---|---|---|
| `/` | Home / RootEntry | `screens/HomeScreen.tsx`, `App.tsx:107-115` | session-aware: splash / pending / blocked / welcome / home |
| `/welcome` | Welcome portal | `screens/WelcomeScreen.tsx` | public, no tabs |
| `/login` | Login | `screens/LoginScreen.tsx`, `App.tsx:117-125` | redirects active sessions home |
| `/install` | Install guide | `screens/InstallGuideScreen.tsx` | public, no tabs |
| `/system`, `/states` | DS showcase / states gallery | `screens/SystemScreen.tsx`, `StatesScreen.tsx` | DEV-only (`App.tsx:52-60`) |
| `/library` | Library home | `screens/library/LibraryScreen.tsx` | |
| `/library/term/:term` | Term | `screens/library/LibraryScreens.tsx` | |
| `/library/lesson/:id` | Lesson | same | |
| `/library/session/:id` | Session | same | |
| `/library/subject/:id` | Subject | same | |
| `/library/book/:id` | Book | same | |
| `/read/:scope/:id` | Reader (PDF / media / slides / notebook) | `screens/reader/ReaderScreen.tsx` | immersive, tabs hidden |
| `/me/notes` | Notes | `screens/notes/NotesScreen.tsx` | |
| `/me/tickets` | Legacy redirect → `/tickets/:id` | `App.tsx:139-144` | |
| `/exam` | Exam home | `screens/exam/ExamHome.tsx` | |
| `/exam/practice` | Free practice | `screens/exam/PracticeScreen.tsx` | |
| `/exam/history` | Answer history | `screens/exam/HistoryScreen.tsx` | |
| `/exam/setup` | Timed exam setup | `screens/exam/ExamSetup.tsx` | |
| `/exam/mock/history` | Mock history | `screens/exam/ExamSetup.tsx` | |
| `/exam/run/:sid` | Mock run | `screens/exam/MockRun.tsx` | immersive, tabs hidden |
| `/exam/result/:sid` | Exam result | `screens/exam/ExamResult.tsx` | |
| `/exam/my-designs` | My questions | `screens/exam/MyQuestionsScreen.tsx` | |
| `/exam/pdf-quiz` | PDF quiz | `screens/exam/PdfQuizScreen.tsx` | |
| `/exam/challenge` | Promotion challenge | `screens/exam/PromotionChallengeScreen.tsx` | |
| `/search` | Search | `screens/SearchScreen.tsx` | |
| `/schedule` | Study schedule | `screens/ScheduleScreen.tsx` | |
| `/ai`, `/ai/:id` | AI chat | `screens/ai/AiChatScreen.tsx` | |
| `/ai/image`, `/ai/scribe` | AI image / scribe | `screens/ai/AiImageScreen.tsx`, `AiScribeScreen.tsx` | |
| `/ai/live` | Redirect → `/ai?voice=1` | `App.tsx:248` | |
| `/grades` | Grades | `screens/GradesScreen.tsx` | |
| `/subscription` | Subscription | `screens/SubscriptionScreen.tsx` | |
| `/payment/verify` | Payment verification | `screens/PaymentVerifyScreen.tsx` | |
| `/leaderboard` | Redirect → `/me/badges?tab=compete` | `App.tsx:253` | |
| `/notifications` | Notifications | `screens/NotificationsScreen.tsx` | |
| `/tickets`, `/tickets/:id` | Tickets + detail | `screens/TicketsScreen.tsx` | |
| `/me` | Profile/account | `screens/MeScreen.tsx` | |
| `/me/badges`, `/me/reports` | Badges / reports | `screens/BadgesScreen.tsx`, `MyReportsScreen.tsx` | |
| `*` | 404 | `screens/NotFoundScreen.tsx` | |

### 4.2 Student shared components and systems

- **Shell/layout:** `layout/Shell.tsx`, `Sidebar.tsx`, `TabBar.tsx`, `DesktopHeader.tsx`, `HeaderContext.tsx`, `layout/nav.ts`, `layout/section.ts`.
- **Primitives (`components/`):** `AppBar`, `Brand`, `Button`, `Card`, `Chip`, `IconButton`, `Input`, `ListRow`, `ProgressBar`, `Stat`, `Switch`, `Toast`, `EmptyState`, `Skeleton`, `Sheet`, `Pagination`, `ReportSheet`, `ReaderToolbar`, `PlayerGate`.
- **Overlays/feedback:** `InstallPrompt` (inline card), `NotificationBell`, `DeviceListModal`, `SessionExpiredBanner`, `SwUpdateBanner`, `UpdateOverlay`, `AppErrorBoundary`, `AccessStates`.
- **Media:** `MiniPlayer`, `FloatingVideoPlayer` (+ CSS), `lib/bgAudio.ts`, `bgVideo.ts`, `mediaHost.ts`, `floatWidget.ts`.
- **DS v2 (`design/` + `design/components/`):** `tokens.css`, `base.css`, `ui.css` (legacy), `shell.css`, `glass.css`, `components.css`, `motion.css`, `media.css`, `brand.css`; `DsButton`, `DsChip`, `DsSegmented`, `DsCard`, `DsBadge`, `DsInput`, `DsEmpty`, `DsSkeleton`.
- **Reader sub-system:** `screens/reader/` — `ProtectedReaderView.tsx` (89 KB), `InkToolbar.tsx` (62 KB), `InkLayer.tsx` (67 KB), `MediaView.tsx` (54 KB), `NotebookPanel`, `MindMapPanel`, `PageOverview`, `ThumbnailDrawer`, `VoiceNotes`, `EmbeddedAiStudyPanel`, `CustomColorPicker`, plus nine dedicated CSS files.
- **AI sub-system:** `screens/ai/` — `AiChatScreen`, `Composer`, `ConversationList`, `ChatMessage`, `markdown.tsx`, `useAiChat.ts`, `AiLiveScreen`, `AiScribeScreen`, `AiImageScreen`, `AiVisionModal`.

### 4.3 Landing (`apps/landing/src/landing/Landing.jsx`, `landing.css`)

Single page with sections: sticky header (brand + 4 nav links + theme toggle + CTA) → hero (badges, h1, lead, two CTAs, facts) → emblem showcase with four floating badges → 4 trust metrics → interactive 4-pillar tabbed showcase (each with bullets + mock preview card) → 8-feature grid → 3-step onboarding → platform install tabs (iOS/Android/desktop) → live service status (health ping + 30-day uptime bars) → FAQ accordion → Telegram support banner → footer. Live config: `supportUrl` from `/api/web/auth/config`, health ping every 60 s.

### 4.4 Webadmin (`webadmin/src/app.jsx`)

Hash-routed admin shell: sidebar with 9 permission-filtered nav groups and **25 nav entries mapped to 21 base pages** (4 entries are query variants of the same page), mini-sidebar toggle, breadcrumb topbar, command palette (Ctrl+K, `api.waSearch`), shortcut help (`?`, `g`-then-key), system-health pill, attention badge, owner badge, profile/avatar/logout, skip link. Verifier correction to the initial inventory: `app.jsx:30-75` has 25 entries; `PAGES` at `app.jsx:77-85` has 21 base keys.

| Route | Page | Route | Page |
|---|---|---|---|
| `/dashboard` | Dashboard | `/content` | Content (tabs) |
| `/actions` | Action center | `/questions` | Questions |
| `/operations` | Operations | `/pending-images` | Pending images |
| `/users` | Users | `/exams` | Exams / Grades (tab) |
| `/rbac` | Roles & permissions | `/notify` | Notifications |
| `/ai` | AI admin | `/system` | Health & backup |
| `/ring` | Ring Street | `/settings` | Settings |
| `/tickets` | Tickets | `/analytics` | Analytics |
| `/subscriptions` | Subscriptions (tabs) | `/transfer` | Transfer center |
| `/features` | Feature access | `/growth` | Growth |

Shared: `ui.jsx` (ErrorState, Loading, Modal, Palette, ToastHost, table primitives, ~37 KB), `ContentPrimitives.jsx`, `ObjectInspector`, `SavedViews`, `PersianDatePicker`, `ErrorBoundary`, `DlqCenter`, `HealthCenter`, `analyticsDictionary.js`, `time.js`, `urlState.js`.

---

## 5. Page-by-page audit

_Integrated below from the three parallel audits. Sections are organized by surface; each entry records layout, typography, components, interaction states, visual quality, missing elements, usability, and priority._

<!-- PAGE_AUDIT_START -->
### 5.1 Student PWA — screen-by-screen

Source: dedicated student audit (read-only, 2026-11-29). Vazirmatn, dark-first navy/teal, `data-section` accents, glass confined to chrome, 44px control scale, DS v2 wrappers, RTL `<bdi dir=auto>` discipline, extensive loading/empty/error/disabled patterns and reduced-motion support are the strengths to preserve. `webadmin` pages are covered in §5.3, landing in §6.1.

| Screen | Layout / typography / components | States & interaction | Findings (P0/P1/P2) |
|---|---|---|---|
| **Home** `/` `HomeScreen.tsx:670-849` | Two-column `home-layout`, continue card, InstallCard, four analytics widgets, quick-access grid, exams/tasks; good hierarchy and Persian numerals. | Cold-cache `SkeletonStack` (:757-765), error with server message + retry (:768-788), bespoke continue CTA (:56-77). | **P1** Partial failures in `Promise.allSettled` silently become empty widgets with no inline degradation (:695-717); task toggle optimistic rollback invisible (:731-740). **P2** Analytics gauge animates on mount with no local reduced-motion check (:191-197). |
| **Login** `/login` `LoginScreen.tsx:60-511` | Centred auth card, brand, 8-slot code field with hidden input, offline notice, loading/disabled submit (:471-480), OTP sheet, support/install links. | `role=alert/status` errors, fallback OTP sheet. | **P0** Focus ring lands on the invisible input instead of the visible slots (`auth.css:352-363`) — keyboard users cannot see where they are. **P1** Countdown/polling status has no `aria-live` (:85-92,163). **P2** Visible slots use a `role=presentation` container + click (:396-400). |
| **Welcome** `/welcome` `WelcomeScreen.tsx:20-196` | Nav + hero + 3-tab product preview + 3 steps + footer, one `h1`, theme toggle. | Config fetch silently swallowed (:26-32); support link appears after async config with layout shift. | **P2** Add a skeleton or fallback for the config-dependent support link. |
| **Gates** `GateScreens.tsx:15-214` | Unified `StopPage` with badge, `h1`, numbered steps, recheck, support, sign-out; splash `aria-busy`. | Good; no dead ends. | No P0/P1. |
| **Install** `/install` `InstallGuideScreen.tsx:65-369` | Platform detection, native install prompt or manual steps, share/copy fallback, standalone state. | Local-only, no page error needed. | No P0/P1. |
| **Library root** `/library` `LibraryScreen.tsx:36-238` | Recent list, segmented lessons/references term cards, gate lock with code + subscription CTA (:151-164). | Loading/error/empty complete. | **P2** Recent-list header always says "ادامهٔ مطالعه" even with many items (:83-94), duplicating Home. |
| **Library descendants** `LibraryScreens.tsx:23-318` | Common `LibraryShell` + AppBar back, consistent `DsList` rows/badges, loading/error/empty per branch. | Complete. | **P1** Titles for deeper pages depend on `useLocation().state` (:90-91,139-141); refresh/direct link degrades to generic "جلسه‌ها"/"فایل‌های جلسه" — wayfinding gap. |
| **Notes** `/me/notes` `NotesScreen.tsx:28-165` | KPI strip, paginated note cards, archived-file warning badge. | Complete empty/loading/error with CTA. | **P2** Pagination uses smooth scroll (:154-157) even under reduced-motion. |
| **Search** `/search` `SearchScreen.tsx:70-284` | Sticky search, 350ms debounce, filters, typed result list. | Skeleton/error/empty/initial. | **P1** No result-count live region for assistive tech. **P2** `any` normalization (:93,110) may yield unusable title "—". |
| **Notifications** `NotificationsScreen.tsx:35-376` | Inbox/settings segmented, filter chips, search, per-item pin/read/delete, bulk actions. | Per-state errors/skeletons/empty, toasts. | **P1** Icon-only delete button lacks an accessible name (:307-309). **P2** Raw inline colour for error paragraph (:339). |
| **Tickets** `/tickets`, `/tickets/:id` `TicketsScreen.tsx:29-422` | Two-pane list/detail, mobile detail switching, new-ticket form, closed-ticket notice, bad-param empty. | Validation error, disabled/loading send. | **P2** Delete/danger semantics could be clearer. V2 TK2 (deep link) is fixed. |
| **My reports** `MyReportsScreen.tsx:9-115` | Simple list with status badges and full states. | Complete. | **P1** All layout inline (`:45,82-95`); error is a plain coloured paragraph, not `DsEmpty`/alert. |
| **Payment verify** `PaymentVerifyScreen.tsx:20-122` | Success/error with ref_id/days/date, retry. | Robust. | **P2** Generic skeleton only; error lacks icon-based `DsEmpty`. |
| **Grades** `GradesScreen.tsx:48-248` | GPA hero, credit KPIs, SVG trend bars with progressbar semantics, semester cards. | Empty/error/loading. | **P2** "مشروط" copy applied to GPA < 12 without nuance; V2 GR1 Latin decimal separator still relevant. |
| **Subscription** `SubscriptionScreen.tsx:137-1206` | Very dense but feature-complete: plans, wallet, family, history, gift, trial, payment methods, receipt upload, discount. | Load error, toasts, busy/loading/disabled, file preview. | **P1** Highest inline-style count in screens (39), incl. `fontSize:13` (:875) and `letterSpacing:1` on LTR (:834); purchase busy feedback limited to the button. V2 SB1/SB3 still relevant. |
| **Me** `MeScreen.tsx:81-942` | Profile cards, login-code reveal/copy/regenerate, badges/referral, sheets for profile/security/devices/FAQ/about, theme switch; cached-first paint. | Sheets, switches. | **P1** 26 inline styles incl. physical `textAlign:'right'` (:860) — violates logical-property rule; privacy `Switch` has no visible busy state (:247-256,722-726). **P2** FAQ search empty/error is a plain paragraph. |
| **Badges / leaderboard** `BadgesScreen.tsx:44-403`, `LeaderboardScreen.tsx:36-272` | Showcase slots, progressive/locked tiles with text labels, journey timeline, competition filters, feed reactions; `aria-pressed` and disabled locked states. | Strong semantics. | **P0** Server-supplied `item.icon`/`me.icon` rendered raw (:154,202,270; leaderboard :154,220) can inject emoji, violating V5 §0 zero-emoji rule. **P2** `▲/▼` glyphs (:166), 27 inline styles, no local focus rules in `badges.css`. |
| **Schedule** `ScheduleScreen.tsx:261-1021` + `TasksBoard.tsx:116-539` | Dual agenda/grid views, course-selection sheet, dense badges, task kanban with desktop drag/drop and mobile segmented columns, optimistic updates. | Checkbox has `:focus-visible` (`schedule.css:805`), but draggable cards/drop targets lack visible keyboard focus or announcement; optimistic rollback silent. | **P0** Keyboard users cannot reliably perceive drag/drop state changes (`TasksBoard.tsx:100-107,497-533`); add focus ring + `aria-live` and keep the mobile segmented control as the discoverable keyboard path. V2 S1–S4 (ISO dates, tab wrap, floating week pills, unit-less counts) still relevant. |
| **Exam home** `ExamHome.tsx:77-1045` | Catalog subjects/periods/smart tabs, search/source/difficulty filters, expandable lesson groups, topic chips, KPIs, smart disabled CTAs (:912-976). | Strong disabled labeling. | **P1** Topic fetch failure silently yields empty (:130-147), indistinguishable from "no topics"; no `role=status` for filter loading. |
| **Practice** `PracticeScreen.tsx:36-493` | Focused question card, radiogroup with `role=radio`, flags/report, keyboard 1–4/Enter, feedback, restart/review CTAs. | Strong. | **P2** Global keydown listener re-registered every render (:177-194). V2 E1 (pale submit) still relevant. |
| **Exam setup** `ExamSetup.tsx:42-813` | Catalog/topic selection, count/minute chips, live preview with capacity hints, active-exam conflict, disabled start with hint (:663-677). | Preview failure shows generic "در حال بررسی…" forever (:653-660). | **P1** Add an explicit preview error state. **P2** V2 ES1 step numbering and ES3 desktop strip. |
| **Mock run** `MockRun.tsx:26-352` | Immersive, timer badge, question nav, flag, submit/finish, exit confirmation. | Timer urgent styling with `aria-live=off`; native dialog lacks focus trap/autofocus (:321-349). | **P1** Timer urgency has no accessible announcement; dialog needs focus management. |
| **Exam result / history / mock history** `ExamResult.tsx:23-225`, `HistoryScreen.tsx:15-175`, `ExamSetup.tsx:707-813` | Score ring, verdict, PDF CTA, review cards; KPI strips and paginated history. | `ErrorBlock error={null}` in result (:79), history (:69), mock history (:736) loses server error detail. | **P0** Pass captured errors to `ErrorBlock` so users see actionable text. **P2** `navigate(0)` retry (:736) forces a full reload. V2 ER1/ER2 still relevant. |
| **My questions** `MyQuestionsScreen.tsx:38-333` | Tab mine/create, validation, status badges, edit/withdraw. | Good functionality. | **P1** 15 inline styles including raw `color-mix` (:197); form labels are plain spans, not associated `<label htmlFor>` (:232-319). |
| **PDF quiz** `PdfQuizScreen.tsx:17-494` | Upload/config/quota, processing poll, scope/topic/range chips, interactive quiz, doc/session lists. | Full states. | **P1** Hidden file input behind custom button with no drag/drop affordance (:310-324); 22 inline styles incl. fixed widths (:374,385). |
| **Promotion challenge** `PromotionChallengeScreen.tsx:26-209` | Eligibility state, quiz, result with reward/cooldown. | Good. | **P2** Minor inline spacing/font styles. |
| **AI chat** `AiChatScreen.tsx:69-636` | Two-column desktop / drawer mobile, conversation history with relative dates, starter prompts, streaming messages, jump-to-bottom, quota/blocked banners, attachments/voice. | Strong. | **P2** Deliberate zero-width BiDi chars complicate copy; `--aic-top/--aic-bottom` inline by design (:34-66). V2 AI names inconsistency (G5) still relevant. |
| **AI composer / conversation list** `Composer.tsx:101-445`, `ConversationList.tsx:125-302` | Robust aria (menu, alerts, progressbar), draft persistence, attachment validation. | Strong. | **P2** `aria-invalid` char-count (:382) may be misread as invalid input near the limit; rename-on-blur (:93) may surprise keyboard users. |
| **AI image / scribe / live** `AiImageScreen.tsx:58-307`, `AiScribeScreen.tsx:34-415`, `AiLiveScreen.tsx:419+` | Prompt + ratios + busy/error/locked + result preview; mic recording with timer and job list; rich live state machine with mic/speaker/camera toggles and transcript. | Scribe disables submit while recording (:292). | **P1** AI image busy card has no spinner/progressbar (:241-245); raw colour for errors (:227,307). **P1** AI live has raw hex `#F8FAFC`/`#C4B5FD` (:1211,1214) violating token-only rule. **P2** Capture portals need RTL check; no standalone live route (redirects to chat). |
| **Reader** `ReaderScreen.tsx:42-576` + `screens/reader/*` | Immersive shell, lazy PDF/media/doc views, side panels (AI/notes/map), resizable divider, progress persistence with save-failure flag, report sheet. Rich but intentionally complex (reader CSS 1906 lines + 686 shell lines). | Shared loading/error blocks; save-failure flag. | **P1** AI panel is a `div role=dialog` with backdrop but no focus trap/Escape handler visible (:505-563); side divider drag has no keyboard resizing; side width via inline `style` (:440). V2 R1 (toolbar overflow/44px) and G7 (13px embedded input) still relevant. |
| **404** `NotFoundScreen.tsx:7-35` | Clear Persian copy, back + home recovery CTAs. | Complete. | No P0/P1. V2 NF1 fixed. |
| **DEV tools** `/system`, `/states` | Engineering showcases, DEV-gated in production (`App.tsx:52-60`). | N/A. | **P2** `SystemScreen` shows old v1 palette labels ("آبی رویال الکتریک/نئون") diverging from DS v2 role naming; not user-facing. V2 SY1 fixed. |

**Student shell specifics.** `Shell.tsx:59-64` originally gave a skip link only when nav was shown; the responsive-a11y worker (#82) has unified the shell so all variants expose a skip link and `#main-content` landmark, with explicit nav names, RTL chevron fixes and `<bdi>` wrapping. This is recorded as in-flight, not re-recommended. `TabBar.tsx:26-30` computes the RTL lens with `offsetLeft` + negative transform; hidden on reader/exam-run via `App.tsx:155-161`. `DesktopHeader` supplies one `h1` per page. `Sidebar.tsx:65-66` prevents double-active `/me` vs `/me/notes`.

### 5.2 Landing — see §6.1

### 5.3 Webadmin — page-by-page

Snapshot caveat: `@webadmin-landing` was editing webadmin CSS concurrently (#20/#36); findings reflect the audited snapshot. `DESIGN_DIRECTION.md` was not present in the auditor's worktree; `docs/WEBAPP_DESIGN_V5.md` §1 was used as the effective direction. No disagreements were posted against design-lead's rulings.

**Shell and navigation** (`app.jsx:30-85,155-164,285-336`). Hash router, 24 nav entries in 9 permission-filtered groups, mini-sidebar toggle, breadcrumb topbar, command palette (Ctrl+K, `api.waSearch`), shortcut help (`?`, `g`-then-key), system-health pill, attention badge, owner badge, profile/avatar/logout, skip link. `index.html` has correct fa/dark/rtl bootstrap. `styles.css` implements controlled glass (`:1757-1765`), gentle elevation (`:1528-1533`), focus ring (`:802-806,1682-1684`), reduced-motion guards and RTL logical properties (`:814-825`).

- **P1** Query-variant nav items (نمرات, برنامه, رسیدها, تخفیف‌ها) produce **two** `aria-current="page"` elements: `/exams?tab=grades` highlights both "آزمون‌ها" and "نمرات" (`app.jsx:296-297`). Map nav variants to a canonical base and keep exactly one current page. The verifier also found no `role="tabpanel"` anywhere in webadmin and all tabs focusable (`ui.jsx:91-92`) while the global arrow handler (`app.jsx:224-242`) moves focus and clicks — implement roving tabindex for a consistent ARIA tablist.
- **P1** `PersianDatePicker.jsx:13-20,23-31` has no `aria-describedby` for Jalali format/min/max, the calendar-trigger button is unnamed, and invalid typed dates have no accessible error; some call sites omit `ariaLabel` (e.g. `AiAdmin.jsx:1678-1679`).
- **P1** Toast dismissal drops keyboard focus (`ui.jsx:34`); `toast(msg,'bad')` (e.g. `Actions.jsx:128`) is neither assertive nor styled because `ToastHost` only recognizes `'err'` (`ui.jsx:31`, `styles.css:464-465`).
- **P1** Topbar notification button is labelled "موارد نیازمند اقدام" but navigates to `/dashboard` (`:316`), not `/actions` — misleading affordance.
- **P2** Sidebar collapses to icon-only under 760px without a labelled toggle state (`:303-304`, `styles.css:1001-1011`).
- **P1** Emoji-as-icon system-wide (≈1600 occurrences across 30 files; `app.jsx:32-74`, `ui.jsx:116-191`, `ContentPrimitives.jsx:130-145`), contradicting V5 §0/§18 zero-emoji and the single SVG family. Do a staged retrofit (shell + buttons first), not a one-shot rewrite.

**Shared components** (`ui.jsx`). Strong: ToastHost with split live regions (`:4-42`), PageHeader/SectionHeader/FilterBar/Field/FormSection/Tabs/SegmentedControl (`:45-102`), Loading variants (`:105-114`), Empty (`:116-125`), ErrorState (`:127-151`), NoPerm (`:153-158`), date/status/scope badges (`:165-190`), DataTable with selection/sort/density/pager (`:211-322`), Drawer/Modal/Confirm with focus trap and scroll lock (`:335-430`), DiffViewer/Timeline/ChartCard/Palette/KpiCard/KpiGrid/Toolbar/Section/KeyValue (`:432-692`). Other shared: `ContentPrimitives.jsx` (16 exports), `DlqCenter.jsx:18-133`, `HealthCenter.jsx:80-236`, `ObjectInspector`, `SavedViews`, `SmartQueryBuilder`, `PersianDatePicker`, `api.js` (cached GETs, friendly errors, 30s timeout).

- **P0** `DlqCenter.jsx:49` passes `msg=` to `ErrorState` (which expects `error=`), so the error text is silently lost; `DlqCenter.jsx:42` uses `toast(kind='bad')` while `ToastHost` realizes only `'err'` as assertive/styled (`ui.jsx:31-40`). `HealthCenter.jsx:109` passes unsupported `variant="cards"` to `Loading`.
- **P1** `DataTable` `<th>` has both `onClick` and a nested sort button (`ui.jsx:288-292`) — double activation/ambiguous semantics. `Palette` input lacks an explicit `aria-label` (`:530`). `KpiCard` uses `div role=button` with inline cursor style (`:599-608`).
- **P2** Duplicate token layers: `webadmin/src/tokens.css` (Hym adapter) and `styles.css:17-126` (local `--c-*` + aliases). Document the mapping; do not change values in this round.

**Per-page summary** (see the helper findings on board #39/#42/#48/#61/#80 for full line-level detail):

- **Login** — Centred panel, good OTP field (`dir=ltr`, 6 digits `:52-55`). **P1** Validation only via transient toast, no inline field errors (`:12,22`); busy shows bare "…" (`:46,58`); no resend-code action despite 5-minute expiry. **P2** No `autocomplete`/`autoFocus`; 10px letter-spacing on OTP in RTL (`styles.css:500`).
- **Dashboard** — KPI grid + live-pulse/automation bars + attention groups. **P1** DLQ requeue has no Confirm (`:189,120-121`); insight/attention cards are clickable divs without keyboard activation (`:237,276-277`). **P2** Pulse/action bars do not stack reliably ≤760 (`styles.css:1803-1812`); 44 inline styles.
- **Actions / Operations** — Attention cards and operation grid use shared primitives; states mostly complete. **P1** Several Operations tools fail silently. **P2** Wizard step divs not keyboard-focusable; tiny unlabeled ↩️ icon buttons.
- **Users** — Dense table + drawer with tabs, strong selection bar. **P1** Dry-run call argument order is wrong (`:384` signature vs `:720` call), so the riskiest bulk preview cannot work; bulk block/message execute with no Confirm (`:527,682-731`); clickable KPI div lacks focus/aria (`:537-541`). **P2** 275 inline styles, 12px hard-coded type, English labels (`:819,831,834,910,925,971,999,1044,1067,1096-1097,1106,1157`), table has no empty prop (`:649-652`), raw `days_left` (`:1556`). *(Correctness item needs owner assignment, not the CSS worker.)*
- **Content + contentTabs** — Best-structured page (ContentShell/Workspace/Pane primitives). **P1** No Confirm before dropping intake edits (`:388,434`); retry only clears error without re-request (`:542`); load-more has no busy guard (`:633-640`); weekly scan errors only in toast (`:1030-1035`); rollback publish destructive with no Confirm (`:2432-2434`); `<44px` buttons (`:3288-3295,3354-3367`); blank student preview for zero hits (`:533-540`). **P2** ≈211 inline styles with 10–12px text/raw rgba; FAQ count uses Latin digits (`:4746`); status chips colour-only (`:4997-5009`).
- **Questions** — Tables + filters, decent states. **P1** `PageHeader` overloaded with 8+ actions including selection-only ones (`:183-197`); date pickers/radios lack accessible labels (`:211-212,287,372`). **P2** CLI snippet lacks `dir=ltr` (`:413`); 63 inline styles.
- **Exams / Grades** — Exams/Grades tabs, calendar, table. **P1** GradesTab uses ad-hoc header instead of `PageHeader` (`:301-306` vs `:83`); RTL pager arrows reversed (`:365-367`); wizard steps are clickable divs (`:157-164`); silent stat failures (`:55,266`). **P2** 12px inline text, busy label just "⏳ …" (`:236`).
- **PendingImages** — **P1** Non-403 load error leaves a permanent spinner (`:23-26,68`); file attach mutates on select with no size/type validation or Confirm (`:31-40,59,78`); bulk results unguarded (`:80`). **P2** Inline 220px maxWidth / 11px code text.
- **Features** — **P1** Denied/error rendered as bare text (`:29-30,176`); edit/rollback enabled during save (`:52-53`). **P2** Unlabeled ↩️ icon buttons (`:53`), 8-column table without horizontal-scroll wrapper, ✓/✗ glyphs without accessible text.
- **Growth** — **P1** Silent stat errors (`:70,175`), config saves immediately on every change with only a global busy (`:85,108-119,127-128,192-208`). **P2** Hardcoded 12/20px (`:218-219`), RTL arrow direction (`:161-163`).
- **Rbac** — **P1** `PermMatrix` checkbox toggles call the API immediately with optimistic state and no rollback/busy (`:148-155`); intake lookup error swallowed (`:278`); edit-user modal can nest modals (`:442-449`). **P2** "Effective Permissions" English heading (`:366`); server colour swatches have no contrast guard (`:60,113,360`); huge matrix with physical `right` sticky column (`:106,109,123`). States otherwise good.
- **Settings** — **P1** Save button appears only when edited with no cancel/reset (`:159-161`); validation errors are plain inline `--bad` text (`:204`); channel errors swallowed (`:229-231`). **P2** Bare `marginTop:16`.
- **Tickets** — Three-pane console, good conversation styling. **P1** List item `role=button` div contains a nested checkbox (invalid interactive descendant, `:172-176`); CSV export has no busy/error (`:115-116`); busy state shared by reply/note/close. **P2** Canned reply select value fixed (`:239-242`); no auto-scroll on new bubble.
- **Audit** — Timeline + diff viewer + inspector, strong state handling. **P1** Undo uses plain `Modal` not `Confirm danger` (`:188-211`); CSV no busy state (`:125`); "باز" count overlaps resolved statuses (`:122`). **P2** English severity labels (`:130-135`) and "Correlation ID" (`:232`); 8-column filters no ≤760 rule.
- **Analytics** — Most mature page with per-domain Empty/Error states. **P1** Compare selector/CSV have no visible effect on many cards (`:407,414` vs `:62,275`); AI/exam/system loaders only fire on tab change (`:365-367`); refresh uses stale closures; days input clamps silently. **P2** RTL-reversed "مشاهده جزئیات ←" (`:63,152,169,229`); `role=img` bars expose values only via title.
- **Subscriptions** — Strongest state coverage (13 Loading / 11 Empty / 11 Error), good Confirm patterns (`:352-365,380-386`). **P1** Raw status strings in trace/history despite FA maps (`:19-21,698,930`). **P2** Two DataTables lack explicit Empty (`:299,775`); refresh ↻ unlabeled (`:1081`); 129 inline styles.
- **Notify** — Wizard + broadcast templates, SavedViews. **P1** Wizard step rail clickable div without keyboard support (`:227-230`); `removeSaved` deletes drafts with no Confirm (`:178-181`). **P2** English labels (Recipients/Success/Failed/Status/Source/Retry Failed/Bot/Web, `:527-532,453-457`); SavedViews omits `kind` filter (`:291,298`).
- **System** — Health card grid + DLQ + backups + jobs. **P0** Native `window.prompt()` for a destructive reset (`:380`) breaks the clinical-glass dialog pattern and accessibility. **P2** Outbox card absent when jobs empty, breaking the `?focus=outbox` deep link (`:195` vs `:74-75`); raw English labels, Latin `toFixed(2)` digits (`:305`), forced-open error details (`:228`). *(Needs owner assignment.)*
- **AiAdmin** — Chat, personas, usage. **P1** Unlabeled 🗑 icon buttons (`:1793,1867`). **P2** Hardcoded `fontSize:13` and rgba highlight (`:1582,1420-1423,1339`), raw `{elapsed_sec}s` (`:1653`), inline `1fr 1fr` grid (`:2062`).
- **RingStreet** — **P0** Hard-off/reconcile/purge mutate data with no Confirm (`:225-230`, `:592`); irreversible operations presented as ordinary buttons. **P1** `ForceMatch` closes the modal before awaiting the result (`:592`); icon-only buttons unlabeled (`:139,158`); `rowKey` uses `Math.random()` causing remount/focus loss (`:246`). **P2** Raw action keys shown in Persian UI, local KPI grid instead of shared `KpiGrid`. *(Needs owner assignment.)*
- **TransferCenter** — Four capability cards + safety rules. **P1** No Empty state when the user lacks all permissions (`:31-35`); busy "⏳" has no `aria-live` (`:29-30`). **P2** Safety cards do not stack ≤760 (`styles.css:258`); copy truncated with no detail affordance.

**Webadmin responsive note.** Actual breakpoints in `styles.css` are 1380/1366/1150/1050/980/900/820/760/720/640/620/600; there is no `≤1100` or `≤520` rule. Targeted wrap/stack fixes at the existing 760/640 breakpoints are sufficient; no new breakpoint system is needed. Key hotspots: `.g2 minmax(380px)` (`:256`) forces overflow below ~430px; Dashboard bars (`:1788-1812`), Analytics nav (`:1458-1475`), Tickets three-pane (`:619-627`) and Audit filters (`:888-893`) need ≤760 treatment.
<!-- PAGE_AUDIT_END -->

---

## 6. Cross-cutting design-system and token audit

<!-- TOKEN_AUDIT_START -->
This section consolidates the landing audit and the token/design-doc consistency matrix from the dedicated helper pass. All paths are relative to the repo root.

### 6.1 Landing audit (`apps/landing`)

**Inventory.** One static route. Sections: sticky glass header with brand/nav/theme/login (`Landing.jsx:481-528`); hero + emblem showcase + floating badges (`:531-648`); four trust metric cards (`:650-667`); four-tab pillar showcase with mock preview (`:669-798`); eight-feature grid (`:800-826`); three-step onboarding (`:828-849`); device install tabs (`:851-909`); live status/uptime panel (`:911-1027`); FAQ `<details>` (`:1029-1045`); final CTA (`:1047-1077`); footer (`:1080-1106`).

**Layout and typography.** A single `h1` (`:546`), correct `lang="fa" dir="rtl"` and theme bootstrap (`index.html:1-8,44-63`), 16px/1.85 body (`landing.css:305-321`), 44px actions (`:421-443`), and a skip link (`Landing.jsx:477-479`). Old audit P0 L1 (hero overflow), L2 (duplicate CTA) and LD1 (wrapping nav) are **fixed** (`:559-576,1886-1899`; one primary CTA per view). Remaining: at ≥880px the pillar content/preview sit side-by-side with 14px bullet text and clipped-height preview (`:1880-1883`); the 4×4 grid makes eight feature cards dense at 1024 (`:1890-1898`); several small labels are 11.5–12px (`:652,:1148,:1201,:1670`) at the 12px floor.

**Components and interaction states (audited snapshot; partly superseded by the landed slice — see below).** Pillar and platform tablists used real `role="tab"`/`aria-selected`/`aria-controls` (`:680-706,864-888`), but at audit time neither implemented arrow-key roving focus, the platform tabpanel had no association, and no tabpanel was focusable. Service health was a colour-only dot with no visible status text or `aria-live` (`:917-933,1512-1530`); uptime bars are empty `<div>`s readable only via hover `title` (`:965-972`), so keyboard/screen-reader users cannot read the 30-day history. The refresh button had no `disabled`/`aria-busy` during fetch (`:947-956`). The support URL config failure still has no error copy.

**Post-audit landing slice (landed by @webadmin-landing/@landing-polish, #59/#108).** QA confirms the shared-root `Landing.jsx` now adds `handleTablistKeys` + roving `tabIndex` (RTL-aware Arrow/Home/End) to both tablists, platform-tabpanel `aria-controls`/`aria-labelledby`, a visually hidden `aria-live` health status, `aria-busy`/disabled refresh, and `text-wrap: balance` headings. Those three a11y findings above are therefore **resolved in the landed code**; they remain documented here as the audit-snapshot baseline. The uptime-bar keyboard legend, support-config error copy, data-honesty P0 and motion/glass findings remain open. QA also flagged two follow-ups on the landed slice: a Persian placeholder wrapped in `dir="ltr"` in webadmin `Login.jsx:43-44` (prefer `dir="auto"`), and physical `inset` box-shadows in webadmin `styles.css:385,870` (prefer logical indicator).

**Visual quality / motion.** Retain one purposeful accent, not a storm: universal reveal JS adds fade-up to nearly every section child (`Landing.jsx:347-376`, `landing.css:327-345`), plus four infinite float keyframes (`:826-855`), aura pulse (`:752-774`), pulsing dots (`:665-675,1518-1522`) and scroll drift (`:349-363`). This contradicts `WEBAPP_DESIGN_V5.md:31,36` (one notable motion, no per-element fade-up or infinite loops). Glass is applied to every content card (`landing.css:1961-1979`), contradicting V5:33 ("glass limited to navigation, cards matte") and `WEBAPP_DESIGN_PLAN_V3.md:371`. Five tone families (`:213-237`) exceed the V5 one-accent-plus-status model.

**P0 data honesty.** `Landing.jsx:454-467` hard-codes 29 of 30 uptime bars as "up" and `:963` hard-codes ۹۹.۹۸٪; all four service cards are hard-coded healthy (`:981-1023`) even when `fetch('/api/health')` (`:409-431`) is degraded or unreachable. Either render real API fields or label the panel explicitly as illustrative demo data. This is a trust problem on the public page, not a visual polish item.

**Other P2.** `۲۴/۷` uses a Latin slash (`:93`); FAQ first item duplicates hero copy; footer lacks privacy/terms/contact links (`:1088-1100`).

### 6.2 Token/design-doc consistency matrix

**Implemented.** Vazirmatn self-hosted for Arabic+Latin (`landing.css:11-24`, `base.css:7-21`); RTL/fa-IR HTML (`index.html:2`); skip link and visible focus (`landing.css:390-410`); 44px targets (`:421-443,1549-1566`); reduced-motion/transparency handling (`:340-383,2017-2028`); shared `humsyar.theme` key (`Landing.jsx:77-87,337-343`); shared `--lg-*` glass values (`landing.css:1906-1939` vs student `tokens.css:1006-1055`).

**Not implemented / drift (P0–P1).**

| Area | Evidence | Ruling |
|---|---|---|
| Landing has zero `--hym-*` references | 128 hex literals, 108 `rgba()`, 5 `!important` in `landing.css`; imports the dark-first miniapp adapter `apps/landing/src/styles/tokens.css:173,366,244-330` (obsolete `#3B82F6 → #3D86FF`); student `tokens.css:24` uses brand-600 `#2563EB`. Ratchet excludes landing entirely. | Define one source of truth (import student tokens into landing or publish a small cross-app token package); stop maintaining duplicated `--lp-*`/`--lg-*` copies (`landing.css:27-94,1906-1939`). |
| Webadmin adapter ramp and shape drift | `webadmin/src/tokens.css:9-18` brand-600 `#4F46E5` vs student `#2563EB`; `:21-30` teal ramp vs student cyan `:31-43`; radii `4/8/10/14/18` (`:114-118`) vs global `6/10/14/20/28`; durations `140/200/280` (`:125-127`) vs global `150/220/340`; legacy spacing alias 6/10px (`:295-303`); 44px button but 34px small button (`:310-313`). | Treat as a deliberate dense-dark adapter and document deviations; use semantic names, never raw ramp values in components. Small controls must not appear on touch. |
| `docs/DESIGN_SYSTEM.md` stale/inaccurate | `:48-65` publishes warm-paper surfaces `#F7F3EA`/`#14110C` and brand `#1740B8` that do not exist in code (`tokens.css:200,306,24`); `:143-150` calls the app `/app` and "miniapp only", contradicted by `WEBAPP_DESIGN_V5.md:14-15,40-52`; `:309-315` file locations stale; 40px buttons (`:193`) contradict 44px floor; `:229-232` sets `outline:0` on input focus without a focus-visible rule. | Reconcile before implementers rely on it; design-system agent has begun a drift log in the root `DESIGN_SYSTEM.md`. |
| `docs/design/DS_V2.md` status/baseline stale | `:4` says no screen migrated but `shell.css:1-5` and `components.css:713+` show Wave 3/4 migration underway; `:176` ratchet baseline 348/418 vs current QA baseline 138/200 (board #19). | Refresh status and baseline; future audits must not use stale numbers. |
| `docs/UIPRO-DESIGN-DIRECTION.md` claims vs code | `:30-31` claims Swiss minimalism with no decorative shadows/gradients and `:44` one accent, while `landing.css:78-93,752-768,1485` use gradients/glows and `:213-237` defines five tone families; `:32` preserves `#3D86FF`/`#2ADAD7` which landing never uses. | Keep the documented intent, fix the code (matte cards, one accent), then update claims to measured reality. |
| `docs/SYNC_DESIGN.md` gap | `:6-72` covers data sync only, no design-token section. | Add a cross-app token sync contract if one is expected. |
| Persian type drift in legacy CSS | `base.css:177-181` `.tiny` 11px; `ui.css:101,107` 11/14px; `ui.css:265` paper kicker 9.5px + uppercase + tracking; `base.css:144,156` and `ui.css:86,102,248` letter-spacing on Persian selectors — contradicts `DS_V2.md:91,158-159` and design-lead ruling #24. | Lower-case legacy drift without touching screen logic; no tracking/uppercase on Persian text. |
| Motion conflict (now resolved in source) | `motion.css:11,14` 260ms with overshoot and `landing.css:1922` `--lg-spring` overshoot vs 120–220ms no-bounce ruling. Motion specialist normalized `motion.css` to 220ms canonical sheet (board #47/#51); landing spring remains. | Treat landing spring as P2 follow-up; do not reintroduce bounce in student. |
| Student desktop input density | `tokens.css:409-415` drops input to 14.5px on fine pointers, explicitly allowed by `DS_V2.md:62` (no iOS zoom on `pointer:fine`). | Acceptable; keep the coarse-pointer 16px floor. |

**Disagreements to the board (not edited by this audit):** design-system (#40) treats webadmin token divergence as an intentional dense-dark adapter rather than drift to be corrected; landing-tokens assigns it P0 source-of-truth drift. Resolution: the values may stay different, but the *contract* must be documented and components must consume semantic roles only. No designer edited another agent's file.
<!-- TOKEN_AUDIT_END -->

---

## 7. Prioritized recommendations

All items evolve the existing Persian RTL clinical-glass identity. None invents functionality or proposes an unrelated redesign. Owners are suggestions; the coordinator assigns final ownership. Items already in flight by the implementation workers (#38/#53/#59/#82/#87) are marked as such.

### P0 — trust, safety, and blocking legibility

| # | Finding | Fix | Owner/status |
|---|---|---|---|
| P0-1 | Landing hard-codes 99.98% uptime, 29/30 "up" bars and four "healthy" service cards while `/api/health` may be degraded (`Landing.jsx:454-467,963,981-1023`) | Render real API fields or label the panel explicitly as illustrative demo data. | needs owner |
| P0-2 | Webadmin `RingStreet.jsx:225-230,592` executes hard-off/reconcile/purge with no Confirm; `System.jsx:380` uses native `window.prompt()` for a destructive reset | Use shared `Confirm danger` with explicit impact text (count + actor). | needs owner/coordinator assignment (escalated #66; CSS worker explicitly not authorized for logic) |
| P0-3 | Student exam result/history/mock history pass `ErrorBlock error={null}` (`ExamResult.tsx:79`, `HistoryScreen.tsx:69`, `ExamSetup.tsx:736`), hiding server errors | Pass captured errors; keep `DsEmpty`/retry layout. | frontend worker |
| P0-4 | Login code-field focus is invisible (`auth.css:352-363`); schedule drag/drop and Reader divider have no keyboard-visible state (`TasksBoard.tsx:497-533`, `ReaderScreen.tsx:429-435`) | `:focus-within` ring on visible slots; focus ring + `aria-live` and keyboard equivalents for drag/divider. | responsive-a11y partially landed (#82); remaining items need owner |
| P0-5 | Server-supplied badge/rank icons can inject emoji into the student UI (`BadgesScreen.tsx:154,202,270`; `LeaderboardScreen.tsx:154,220`) | Sanitize to sprite icon names/text glyphs; enforce V5 zero-emoji rule. | frontend worker |
| P0-6 | Webadmin `DlqCenter.jsx:49` discards error text (`msg=` vs `error=`); `Users.jsx:720` dry-run argument order breaks the riskiest bulk preview | Correct the props/arguments — these are reliability defects in primary workflows, not styling. | needs owner/coordinator assignment |

### P1 — consistency, states, responsiveness

1. **Semantic token contract (design-system, #38/#40/#53).** Keep webadmin's dense-dark adapter values but document the mapping; components must consume semantic roles only. Publish one source of truth for landing instead of duplicated `--lp-*`/`--lg-*` copies (`landing.css:27-94,1906-1939`). Reconcile `docs/DESIGN_SYSTEM.md` and refresh stale `DS_V2.md` status/baseline.
2. **State vocabulary.** Adopt `DsNotice`/`ErrorBlock`/`DsEmpty`/`DsButton` consistently: landing health text + `aria-live` + `aria-busy`; student `MyReports`, subscription, AI image/scribe errors; webadmin per-panel `ErrorState`/`Empty` with retry for swallowed errors (`Growth:70,175`, `PendingImages:23-26`, `Settings:192,229-231`, `Tickets:71-75`, `Rbac:278`, `Features:30,81,176`, `Exams:55,266`, `contentTabs:1030-1035`).
3. **Destructive-action confirmations** in webadmin beyond P0-2: `Dashboard.jsx:189`, `PendingImages.jsx:78`, `Audit.jsx:188-211`, `Content.jsx:388,434`, `contentTabs.jsx:2432-2434`, `Notify.jsx:178-181`.
4. **Persian formatting and BiDi.** `Intl.NumberFormat('fa-IR')` for digits/separators; `<bdi dir=auto>` for Latin identifiers; no monospace Persian placeholders; fix RTL pager arrows (`Exams.jsx:365-367`, `Growth.jsx:161-163`) and reversed "مشاهده جزئیات ←" (`Analytics.jsx:63,152,169,229`).
5. **Library/exam wayfinding.** Route-derived titles instead of `useLocation().state` (`LibraryScreens.tsx:90-91,139-141`); explicit preview error state (`ExamSetup.tsx:653-660`) and topic-fetch failure state (`ExamHome.tsx:130-147`); exam submit enabled/disabled contrast.
6. **Accessibility semantics.** Convert clickable divs to buttons or add role/tabIndex/Enter-Space (`Dashboard.jsx:237,276-277`, `Exams.jsx:157-164`, `Notify.jsx:227-230`, `Tickets.jsx:172-176`); label icon-only buttons; `role=tabpanel` + roving tabindex (`ui.jsx:91-92`); `PersianDatePicker` descriptions/validation; `aria-live` for search counts, exam timer urgency and optimistic rollback.
7. **Responsive composition.** Student: replace legacy 10–11px `design/ui.css:20-21,101,107,338,391,403,408` with `--hym-fs-*` where touched, and prefer two-pane/week-grid layouts on desktop (V2 D1/PD1/ES3). Webadmin: at existing 760/640 breakpoints, make `.g2 minmax(380px)` safe below ~430px (`styles.css:256`), stack Dashboard bars (`:1788-1812`), wrap Audit filters (`:888-893`) and Analytics nav (`:1458-1475`). Landing: matte content cards (`:1961-1979`), reduce dense 4×4 grid at 1024.
8. **Reader toolbar** (V2 R1): collapse the overflowing ink bar into a 56px floating pill with tools in a sheet; 44px targets; keep reader paper matte.
9. **Landing motion** (P1): one purposeful accent (emblem drift or aura), remove per-element reveal plus four infinite badge floats, aura pulse, pulsing dots and scroll drift; keep reduced-motion hard stop.

### P2 — polish and systematization

- Raise remaining 11–11.5px labels to the 12px floor; remove Persian letter-spacing/uppercase in `base.css:144,156` and `ui.css:86,102,248,265`; keep the 14.5px desktop input only on `pointer:fine`.
- Reduce inline-style drift in the highest-count screens (`Users.jsx:275`, `contentTabs.jsx:211`, `AiAdmin.jsx:147`, `Subscriptions.jsx:129`, student `SubscriptionScreen:39`, `Leaderboard:27`, `PdfQuiz:22`) using additive utility classes; never increase `ds:ratchet` counts.
- Staged webadmin emoji-to-SVG retrofit, starting with shell + buttons (`app.jsx`, `ui.jsx`), not badges in one shot.
- Webadmin `toast(kind)` normalization, focus restoration on dismissal, `KpiCard` native button, `DataTable` duplicate click target.
- Landing `۲۴/۷` slash, footer privacy/terms/contact links, FAQ duplicate hero answer.
- Reduced motion: the student auditor's addendum (#95) pointed to screen-local CSS files with no `prefers-reduced-motion` blocks, but the motion specialist (#87/#138) confirmed the global `motion.css`/`base.css` blocks neutralize CSS animations and transitions there. The real residual gap is **JS `behavior:'smooth'` scrolling**, which CSS guards cannot stop: `screens/reader/components/TextLayer.tsx:174,267`, `screens/reader/EmbeddedAiStudyPanel.tsx:312`, `screens/reader/ProtectedReaderView.tsx:1041,1336`, `screens/exam/HistoryScreen.tsx:153`, `screens/notes/NotesScreen.tsx:156`. Gate these with `prefersReducedMotion()` from `lib/motion.ts` (round-2 owners #136/#139). Keep landing spring (`landing.css:1922`) as the only known overshoot follow-up.
- Documentation hygiene: refresh `DS_V2.md:4,176`, add a token section to `SYNC_DESIGN.md`, correct `DESIGN_SYSTEM.md` stale paths/40px buttons/focus rule, align DEV `SystemScreen` showcase copy to DS v2 role language.

### In-flight changes captured during this audit (not recommendations)

- Install banner → inline home-only card (`InstallPrompt.tsx:1-9,110-147`); 404 dev notes removed (`NotFoundScreen.tsx:6-32`); ticket deep link added (`App.tsx:255-256`); `/system` + `/states` DEV-gated (`App.tsx:52-60`).
- Motion normalized to 220ms canonical sheet / ~140ms exits with transform/opacity and final-state reduced-motion keyframes (`MOTION_AUDIT.md`, `motion.css`; board #47/#51/#87).
- Landing a11y pass (#59): roving tabindex + RTL arrow-key navigation on both tablists, platform tabpanel association, refresh `aria-busy`/disabled, visually-hidden `aria-live` health status, `text-wrap: balance`. **Data-honesty P0-1 remains open** (`Landing.jsx:963` still hard-coded at audit close).
- Unified student `Shell` skip link/landmark, labelled nav, `Sheet` focus trap and notification popover focus handling (#82). Non-blocking QA note: `Sheet.tsx` still has 260ms/240ms timings to align to the 220/140 canonical tokens (#89).
- `DsNotice` primitive plus a type fix (`Omit<HTMLAttributes<HTMLDivElement>, 'title'>`) were in flight at audit close (#85); coordinator re-landing before final QA.
<!-- RECOMMENDATIONS_END -->

---

## 8. Audit limitations

- No live browser/screenshot harness was run in this pass; visual judgements marked V2 come from the recorded 868-shot review in `docs/audit/VISUAL_AUDIT_V2.md`, and current-code claims were checked by reading source.
- Webadmin and reader files are very large (`contentTabs.jsx` 5,329 lines, `ProtectedReaderView.tsx` 89 KB, `InkToolbar.tsx` 62 KB); findings for those areas are sampled at structural level and called out where representative.
- Actual iOS Safari blur, safe-area and keyboard behaviour cannot be verified on this Windows workspace (same caveat as `docs/WEBAPP_DESIGN_V5.md` §5).
- This document is a design audit only; implementation ownership stays with the frontend workers and the design lead.
