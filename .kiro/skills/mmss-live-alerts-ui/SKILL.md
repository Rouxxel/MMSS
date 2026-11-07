---
name: mmss-live-alerts-ui
description: "How to build the MMSS alert banner, Alerts page, verification card, class legend, Sources page, login, and live view in the Next.js frontend. Use when writing or changing anything in features/alerts, features/verification, features/classes, features/sources, features/live, the root layout alert banner, sound handling, the live image polling, 401 handling, or accessibility of urgent alerts."
---

# Alerts, candidates, and live view UI

Specs: `.kiro/specs/mmss-frontend/requirements.md` (requirements 13 to 15) and `design.md`. Wording rules: `.kiro/steering/ai-safety.md`. Also read `mmss-ui-design` and `mmss-api-client`.

## Wording that must appear and must not appear

| Show | Never show |
| --- | --- |
| "Review recommended" | "Threat", "danger", "armed", "suspect" |
| "Possible firearm-like object", "Possible bladed object", "Possible blunt object" | "Weapon detected" about a person, "gunman" |
| "Automated check: confirmed / not confirmed / inconclusive / unavailable" | "Threat confirmed" |
| "Smoke-like region", "Flame-like region" | "Fire confirmed" |
| "Hazard label: radioactive, attached to: drum" | "Radioactive threat" |
| "overlaps the box of track #17" | "held by", "carried by" |
| "Faces and plates are blurred." | "Anonymous" (blurring is not anonymity) |

Show the alert message exactly as the API returns it. Do not rewrite it.

## Alert banner

Mounted once in the root layout so it appears on every route.

```tsx
export function AlertBanner() {
  const { data } = useActiveAlerts();               // polls /api/alerts?status=active every 2 s
  const alerts = data?.items ?? [];
  const newest = alerts[0];
  useAnnounceOnNew(newest?.alert_id);               // ref tracks the last announced ID
  if (!newest) return null;
  return (
    <div role={newest.level === "urgent" ? "alert" : "status"}
         aria-live={newest.level === "urgent" ? "assertive" : "polite"}
         className="...">
      <LevelLabel level={newest.level} />           {/* text "Urgent" or "Notice", plus color */}
      <p>{newest.message}</p>
      <Link href={`/incidents/${newest.incident_id}`}>Open incident</Link>
      <AckButton alert={newest} />
      {alerts.length > 1 && <span>{alerts.length - 1} more</span>}
    </div>
  );
}
```

- Announce only when a new alert ID appears, not on every poll.
- The banner never auto-dismisses. Only acknowledgment clears it.
- Multiple alerts: show the newest and a count linking to the Alerts page.
- The banner is keyboard reachable and does not trap focus.

### Sound

Browsers block autoplay until the user interacts with the page.

- Provide an "Enable sound" button. On click, play a short silent or quiet clip once to unlock audio, then remember the choice in `localStorage` (`mmss.sound`).
- Play a short bundled sound (a file in `public/`) when a new urgent alert appears and sound is enabled. No remote audio.
- Always provide a visible mute toggle. Sound is never the only signal.

## Acknowledge dialog

- Fields: reviewer name (from `localStorage`, editable), optional note (max 2000).
- Calls `POST /api/alerts/{id}/ack`. On success invalidate the alerts queries.
- Show the result as a Human decision with name and time.
- Acknowledging does not change how the incident status is displayed.

## Alerts page

Table with level, message, incident link, status, created time, acknowledged by. Filters for status and level. Empty state: "No alerts."

## Verification card

Props from the `Verification` contract. Layout:

1. Header: "Automated check" with method label ("Second-opinion detector" or "Vision-language model") and model name.
2. Verdict as text: "Confirmed", "Not confirmed", "Inconclusive", "Unavailable" (plus color).
3. For `crop_redetect`: provenance badge Observed.
4. For `vlm`: description, visible evidence, alternative explanations, provenance badge AI interpretation.
5. Caution line: "An automated check can be wrong. A person decides."
6. Evidence frames (redacted) with seek links.

Show `unavailable` with the reason in plain words ("Timed out", "Not run").

## Class legend and candidate display

- One label table file `features/classes/labels.ts`. Every group has a human label and a color. The text label is always visible.
- Legend toggles per group. Unavailable detectors show "No weights installed" and a disabled toggle.
- Candidate rows: detector name, confidence, number of confirming frames, "attached to: <host>", "overlaps the box of track #N".
- Add a copy-lint test that reads every string in this folder and fails on prohibited terms (shared list).

## Sources page

- Form fields: name, kind, URL (`type="password"`, `autoComplete="off"`), authorization checkbox: "I own this camera or I am authorized to monitor it."
- The Create button is disabled until the box is ticked. The server also checks.
- After creation never display the URL again. Show `url_masked`, `has_credentials`, status, last frame age.
- Test connection button shows the redacted preview image with the caption "Preview (faces and plates blurred)".
- Delete needs a confirmation dialog. Handle `source-in-use`.
- There is no search, browse, or "find cameras" feature. Do not add one.

## Login and 401 handling

- `/login` posts `{ token }` to `/api/auth/login`. The server sets the cookie. Do not keep the token in `localStorage` or state after the request.
- Any 401 from the API client clears query caches and routes to `/login`. Skip this redirect on the login request itself.
- When `GET /api/auth/me` says `required: false`, hide login and logout.

## Live view

```tsx
function LiveImage({ sessionId, intervalMs, active }: Props) {
  const [src, setSrc] = useState<string>();
  const visible = usePageVisible();                 // document.visibilityState === "visible"
  useEffect(() => {
    if (!active || !visible) return;
    let stop = false, prev: string | undefined;
    const tick = async () => {
      const res = await fetch(`/api/sessions/${sessionId}/live/frame?annotate=true`, { cache: "no-store" });
      if (res.ok && !stop) {
        const url = URL.createObjectURL(await res.blob());
        setSrc(url);
        if (prev) URL.revokeObjectURL(prev);        // avoid leaking object URLs
        prev = url;
      }
      if (!stop) timer = window.setTimeout(tick, intervalMs);
    };
    let timer = window.setTimeout(tick, 0);
    return () => { stop = true; window.clearTimeout(timer); if (prev) URL.revokeObjectURL(prev); };
  }, [sessionId, intervalMs, active, visible]);
  return src ? <img src={src} alt="Live view with faces and plates blurred" /> : <Skeleton />;
}
```

- Chain requests (wait for the response, then schedule the next) so slow responses do not pile up.
- Poll at the sampling interval (for example 200 to 500 ms). Pause when the tab is hidden.
- Read `X-Captured-At` to show frame age ("0.4 s ago"). Show "No recent frame" after a few seconds without one.
- Handle `live-not-active` (409) by showing the idle state and a Start button.
- The image is already annotated by the server. Do not draw overlays on it.

### Live status panel

Source health badge (text: Connecting, Online, Degraded, Offline), fps, dropped frames, elapsed time, redaction counts, the retention notice, and the authorization reminder. Start and Stop buttons with errors shown in place.

## Mocks

MSW handlers for `/live/frame` (returns a small generated JPEG or a static test image with blurred placeholder faces), `/live/status`, `/sources` and `/sources/:id/test`, `/alerts`, `/alerts/:id/ack`, and `/auth/*`. Simulate source health changes and a new alert appearing after N seconds.

## Tests

- Banner shows on two different routes, announces once per new alert, acknowledgment shows Human decision.
- Sound stays off until enabled; mute works.
- Source form: Create disabled without the checkbox, no full URL rendered.
- 401 redirects to login; login request does not loop.
- Live image: object URLs are revoked, polling pauses when hidden, 409 shows the idle state.
- Copy lint passes.
- No test or fixture contains prohibited words in user-facing strings.

## Pitfalls

- Using `<img src="/api/.../live/frame">` with a fixed URL, which the browser may cache or load out of order. Use object URLs and chained requests.
- Auto-playing sound on page load.
- Showing the camera URL in a tooltip, title attribute, or error message.
- Using color alone for alert level or class.
- Rewriting the alert message in the UI.
