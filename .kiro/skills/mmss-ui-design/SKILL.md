---
name: mmss-ui-design
description: "How to build the MMSS dark monitoring UI with Tailwind CSS and shadcn/ui. Use when styling screens, creating or changing ProvenanceBadge, PriorityBadge, StatusBadge, or TimeDisplay, writing UI copy, handling loading, empty and error states, adding dialogs or tables, or checking accessibility, contrast, and the rule that status and priority always have a text label."
---

# MMSS UI design

Visual direction: `documentation/product/mmss_project_blueprint.md` section 9.5. UI safety rules: `.kiro/steering/ai-safety.md` and `documentation/quality/SAFETY_AND_PRIVACY.md`. Accessibility target: WCAG 2.1 AA for text (NFR-11). Full conformance still needs manual checks with assistive technology.

## Look and feel

- Dark, calm, operational. Video-first: the player gets the largest area. Panels are quiet; borders instead of heavy shadows.
- Restrained warning colors. Color supports a label, never replaces it.
- No chatbot-style UI, no decorative animation, no gradients for decoration. Small transitions only; respect `prefers-reduced-motion`.
- Tabular numbers for timestamps and counts: `tabular-nums`, monospace for track IDs and times.

## Tailwind and shadcn setup

- Tailwind and shadcn/ui versions move quickly. Check the installed major version and follow its config style (CSS-based `@theme` in v4, `tailwind.config` in v3). Do not mix.
- `npx shadcn@latest init`, then add components as needed: `button badge card dialog alert table tabs tooltip select progress separator skeleton input textarea label`.
- Force dark: `<html lang="en" className="dark">`. Do not ship a light theme.
- Define colors as CSS variables (background, panel, border, foreground, muted, accent) and use them through Tailwind tokens. Never hard-code hex values in components.

Suggested semantic tokens (adjust to the palette you pick; check contrast after):

| Token | Purpose |
| --- | --- |
| `--observed` | Observed blocks (neutral blue-gray) |
| `--ai` | AI interpretation (violet) |
| `--human` | Human decision (green or teal) |
| `--warning` | Medium priority, `analysis_incomplete` |
| `--danger-ui` | High priority, errors. Named for UI state, not for people |

## Badges (all have visible text)

`StatusBadge` labels:

| Value | Label |
| --- | --- |
| `open` | Open |
| `pending_analysis` | Pending analysis |
| `analyzing` | Analyzing |
| `awaiting_human_review` | Awaiting human review |
| `analysis_incomplete` | Analysis incomplete |
| `acknowledged` | Acknowledged |
| `dismissed` | Dismissed |

Run statuses use the same component with their own labels (`queued`, `processing`, `investigating`, `completed`, `completed_with_errors`, `failed`, `cancelled`).

`PriorityBadge` shows "Review priority: Low | Medium | High". It exposes the disclaimer "Priority reflects configured site rules. It does not indicate intent." as visible text near the badge on detail views and as a tooltip in lists. Never write risk, threat, or severity.

`ProvenanceBadge` variants (icon plus text, distinct style each):

| Variant | Text | Shown for |
| --- | --- | --- |
| `observed` | Observed | events, timestamps, measured values, rules triggered, evidence frames, `observations` |
| `ai` | AI interpretation | `interpretations` and summaries with `generation.method = llm` |
| `ai-template` | AI interpretation (template) | `template_fallback` text, and template narrative text |
| `human` | Human decision | reviews and notes |

Wrap each content block in a container with a header row (badge on the left) and a colored left border. The text label must carry the meaning without the color.

Mapping rule: derive the variant from the data (`generation.method`, source type), not from the component that renders it, so a new screen cannot mislabel content.

## Fixed copy (use these exact strings)

| Where | Text |
| --- | --- |
| Next to any priority | Priority reflects configured site rules. It does not indicate intent. |
| Upload screen | Videos are stored locally on this machine in the MMSS data volume and are never uploaded elsewhere. |
| Upload screen (when LLM enabled) | Session name, camera ID, location, and zone names may be shared with the configured LLM provider. |
| Uncertainty (always present) | The video does not establish whether the person was authorized to be in the area. |
| Report footer | The report's `limitations` string from the API |

Language: "anonymous track #17", "entered the configured zone", "remained in the zone for 43 s", "review recommended". See the wording table in `ai-safety.md`. The backend owns the prohibited term list in `backend/src/llm/prohibited_terms.py`; a frontend test should scan `features/` and `components/` strings against it.

## Time

`TimeDisplay` formats `video_timestamp_seconds` as `mm:ss.s` (`h:mm:ss.s` from one hour). If simulated wall-clock time is shown, label it "simulated". Use `<time>` with a machine-readable `dateTime` for wall-clock values.

## Layout patterns

- Workspace: video stage on the left (about two thirds), side column with analysis controls, zone rules, and incident strip, event timeline below or beside the player.
- Tables: dense, sortable only where useful, row click opens detail. Keep a text status column.
- Investigation view: summary on top, timeline and evidence next, then agent cards, uncertainties, limitations, review history, review controls pinned where they are easy to reach.
- Dialogs for destructive actions only (delete session, dismiss with reason). Use the shadcn dialog (Radix) so focus is trapped and returned.

## States

Every data-backed screen handles four states with one shared pattern:

| State | Show |
| --- | --- |
| Loading | skeleton shaped like the content, not a lone spinner |
| Empty | a sentence that says what is missing and the next action (for example "No incidents yet. Run an analysis.") |
| Error | the problem `detail` in place, plus a Retry button |
| Partial | content plus a notice (for example `analysis_incomplete` with the error) |

Errors appear where the content would be. Toasts are optional extras, not the only signal.

## Accessibility checklist

- Text contrast at least 4.5:1 (3:1 for large text and UI borders). Check muted text on panel backgrounds, which usually fails first.
- Visible `focus-visible` ring on every interactive element, including canvas-adjacent handles.
- All actions reachable by keyboard. Logical tab order. Skip link to main content.
- Progress uses `role="progressbar"` with `aria-valuenow`, `aria-valuemin`, `aria-valuemax`. Status text updates in an `aria-live="polite"` region (do not announce every poll).
- The canvas overlay is `aria-hidden`; the event list provides the same information as text.
- Form fields have labels and show errors with `aria-describedby`.
- Do not rely on color alone for track, zone, status, or priority.
- Icons that carry meaning have text; decorative icons are `aria-hidden`.
- Honor `prefers-reduced-motion`.

## Pitfalls

- A colored dot with no label for status.
- Using the words risk, threat, severity, suspicious, or intruder anywhere in copy, test names that render, or mock data.
- Mixing the AI and human styles so a note looks like a model output.
- Hard-coded colors that skip the contrast check.
- Third-party fonts or icon CDNs. Use `lucide-react` from the bundle and local fonts.

## v0.2 additions

See `mmss-live-alerts-ui` for the alert banner, verification card, sources, and live view.

- **Nav items:** Overview, Simulations, Incident Center, Alerts, Event Timeline, Sources, Settings. Show an active-alert count next to Alerts as text.
- **Privacy badge:** `PrivacyBadge` reads "Privacy filter on" with a short tooltip "Faces and license plates are blurred before frames are stored or shown." It appears on the workspace header, run panel, live view, and evidence galleries. It never claims anonymity.
- **Class labels** (always text, plus color): People, Animals, Vehicles, Possible firearm-like object, Possible bladed object, Possible blunt object, Flame-like region, Smoke-like region, Hazard label. One file owns them.
- **Alert level labels:** "Urgent" and "Notice". Alert status: Active, Acknowledged, Dismissed.
- **Verdict labels:** Confirmed, Not confirmed, Inconclusive, Unavailable, always under the heading "Automated check".
- **Source status labels:** Connecting, Online, Degraded, Offline.
- **Provenance:** detector output and second-opinion detector verdicts are Observed. VLM descriptions are AI interpretation. Alert acknowledgments are Human decision. Alert messages themselves are template text: label them "Generated from a fixed template".
- **Fixed copy added:**
  - Next to any candidate: "Automated detection of this object class is unreliable at this distance. The video does not establish what the object is."
  - Live view: "Live view shows blurred frames. Only use cameras you own or are authorized to use."
  - Retention: "Live data is deleted after {n} days."
- **Words never to use:** armed, gunman, threat, danger, suspect, intruder (see the full list in `ai-safety.md`). The word "weapon" appears only inside "weapon-like" group names in settings and docs, not as a headline claim about a person.
- **Unavailable features** are shown disabled with a reason ("No weights installed"), not hidden, so judges see honest status.
