# Aesthetics — Visual Language

Status: **approved** by the user (2026-12-20). Harvested from `documentation/product/mmss_project_blueprint.md` section 9.5, the `mmss-ui-design` skill, and `IMPLEMENTATION_PLAN_FRONTEND.md` (no frontend code exists yet, so no existing tokens). Values marked `(suggested)` are proposals that need the user's approval. Wording and safety copy rules in `.kiro/skills/mmss-ui-design/SKILL.md` and `.kiro/steering/ai-safety.md` are binding alongside this file.

## 1. Intent & Vibe
- An operational investigation tool, not a dashboard or a chatbot: dark, calm, dense but readable, video-first. Color supports a text label and never replaces it.
- References `(suggested)`:
  - **Grafana dark:** quiet panels separated by borders, dense data.
  - **Linear:** restrained palette, crisp typography, keyboard-visible focus.
  - **Video editors' timeline panels (e.g. DaVinci Resolve):** the player dominates and the timeline sits under it.

## 2. Color Palette
Defined as CSS variables and used through Tailwind tokens. No hex values in components. Dark only.

| Token | Value | Role |
| --- | --- | --- |
| `bg` / `surface` / `elevated` | `#0B0F14` / `#121821` / `#1A222D` `(suggested)` | App background, panels, popovers and dialogs |
| `text` / `text-muted` | `#E6EDF3` / `#9AA7B4` `(suggested)` | Body text, secondary text (muted must still be 4.5:1 or better on `surface`) |
| `accent` / `accent-hover` | `#3B82F6` / `#60A5FA` `(suggested)` | Primary actions, links, selection |
| `danger` / `warning` / `success` | `#EF4444` / `#F59E0B` / `#22C55E` `(suggested)` | High priority and errors (`--danger-ui`), medium priority and `analysis_incomplete`, completed and acknowledged |
| `border` / `ring` | `#263140` / `#60A5FA` `(suggested)` | Panel borders and dividers, focus ring |
| `observed` / `ai` / `human` | `#64748B` / `#8B5CF6` / `#14B8A6` `(suggested)` | Provenance: Observed (blue-gray), AI interpretation (violet), Human decision (teal) |

- Dark mode only: `<html className="dark">`. No theme switcher, no light theme.
- Overlay class colors (people, animals, vehicles, candidates) come from one file and always show a text label on the box.

## 3. Typography
- UI and body: the system UI stack (`ui-sans-serif, system-ui, "Segoe UI", Roboto, sans-serif`). No web-font downloads and no third-party font CDN.
- Monospace for track IDs, timestamps, IDs and counts: `ui-monospace, "Cascadia Code", Consolas, monospace`, with `tabular-nums`.
- Scale `(suggested)`: 12 px (meta and labels), 14 px (body and tables, the default), 16 px (section titles), 20 px (page titles). Weights 400 and 600 only. Line height 1.5 for body, 1.25 for headings.
- Times shown as `mm:ss.s` (`h:mm:ss.s` from one hour); simulated wall-clock time is labeled "simulated".

## 4. Spacing, Density & Shape
- 4 px base scale (`space-1` = 4 px up to `space-8` = 32 px). Compact density: table rows 36 px, panel padding 16 px `(suggested)`.
- Radius 6 px for buttons, inputs, cards and badges; 8 px for dialogs `(suggested)`. 1 px borders.
- No shadows on panels; elevation is shown by `elevated` plus a border. Dialogs and popovers may use one soft shadow.

## 5. Component Style
- shadcn/ui (Radix) components, themed only through tokens.
- Buttons: filled `accent` for the one primary action per view, outlined for secondary, ghost for toolbar icons. Height 32 px (36 px for primary form actions) `(suggested)`. States: hover lightens one step, disabled at 50% opacity with `cursor-not-allowed`, visible focus ring.
- Inputs: `surface` background, `border`, `ring` on focus; errors in text below the field linked with `aria-describedby`.
- Badges always contain text:
  - `StatusBadge`, `PriorityBadge` ("Review priority: Low | Medium | High" plus the fixed disclaimer), `ProvenanceBadge` (Observed / AI interpretation / AI interpretation (template) / Human decision), and `PrivacyBadge` ("Privacy filter on").
  - Provenance content blocks have a header row with the badge and a 3 px colored left border.
- Icons: `lucide-react` from the bundle, 16 px, stroke 1.75 `(suggested)`. Icons that carry meaning have text; decorative icons are `aria-hidden`. No illustrations.

## 6. Motion & Interaction
- 150 ms `ease-out` for state changes such as hover, open/close and tab switches `(suggested)`. Nothing animates on entrance. No decorative animation and no looping animation except the loading skeleton shimmer, which is disabled under `prefers-reduced-motion`.
- Feedback: errors appear in place, where the content would be, with a Retry button; toasts are optional extras only.
- Loading uses skeletons shaped like the content. Empty states give one sentence naming what is missing and the next action. Partial states show the content plus a notice.
- Destructive actions (delete session, dismiss with reason) use a confirmation dialog with focus trap and return.
- The alert banner is persistent across routes, uses an `aria-live` region, and its sound is opt-in.

## 7. Layout Principles
- App shell: a left navigation rail (Overview, Simulations, Incident Center, Alerts with an active-count number, Event Timeline, Sources, Settings), and a content area with a maximum width of 1600 px.
- Workspace: video stage about two thirds wide on the left; a side column with analysis controls, zone rules and incident strip; the event timeline below the player.
- Investigation view: summary, then timeline and evidence, then agent cards, uncertainties, limitations and review history; review controls stay reachable.
- Breakpoints `(suggested)`: designed for 1280 px and wider desktops. At 1024 to 1279 px the side column stacks under the player. Mobile is not a target, but must not break the layout.

## 8. Accessibility Floor
- WCAG 2.1 AA: text contrast 4.5:1 or better (3:1 for large text and UI borders). Muted text on `surface` is checked first.
- A visible `focus-visible` ring (2 px `ring`) on every interactive element. Full keyboard operation, a skip link, a logical tab order, and keyboard plus numeric fallback in the zone editor.
- The canvas overlay is `aria-hidden`; the event list carries the same information as text. Progress uses `role="progressbar"` with values.
- Honor `prefers-reduced-motion`. Touch targets at least 32 px.

## 9. Hard Don'ts
- No color-only meaning: no unlabeled status dots, and every priority, status, track, zone and class carries text.
- No gradients, glassmorphism or decorative animation; no chatbot-style chat UI.
- No light theme, no third-party fonts, icon CDNs or any external network request from the browser (telemetry off).
- No hard-coded hex values in components.
- No prohibited words in any copy, test, fixture or mock (risk, threat, severity, suspicious, intruder, armed, gunman, danger, suspect; full list in `ai-safety.md`). "weapon" only inside "weapon-like" group names.
- AI and human content must never share a style. Never present template text as model text, or model text as Observed.
- No hidden unavailable features: show them disabled with the reason ("No weights installed").
