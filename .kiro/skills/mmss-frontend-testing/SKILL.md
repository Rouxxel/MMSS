---
name: mmss-frontend-testing
description: "How to write and run MMSS frontend tests. Use when adding Vitest and React Testing Library tests, fast-check property tests for coordinate math and event merging, MSW-backed component tests, polling tests with fake timers, accessibility checks, or the Playwright end-to-end walkthrough of the demo scenario, including repeat runs for flake detection."
---

# Frontend testing in MMSS

Strategy: `documentation/quality/TESTING_STRATEGY.md` section 7. Definition of done: `.kiro/steering/coding-standards.md`. The save hook runs lint and type checking only, so run tests yourself before pushing.

## Commands

```text
npm run lint
npm run typecheck          tsc --noEmit
npx vitest --run           never plain `vitest` (watch mode blocks)
npx playwright test        end-to-end, needs the stack running
```

## Vitest setup

`vitest.config.ts` essentials: `environment: "jsdom"`, `setupFiles: ["./vitest.setup.ts"]`, `globals: true`, alias `@` to the project root.

`vitest.setup.ts`:

```ts
import "@testing-library/jest-dom/vitest";
import { afterAll, afterEach, beforeAll } from "vitest";
import { cleanup } from "@testing-library/react";
import { server } from "./mocks/server";   // setupServer(...handlers) from msw/node

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => { cleanup(); server.resetHandlers(); });
afterAll(() => server.close());
```

- `onUnhandledRequest: "error"` catches calls to endpoints the mocks do not cover.
- Tests never use the network or the real backend.

## Rendering with providers

```tsx
export function renderWithClient(ui: React.ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}
```

Create a new client per test. Shared clients leak cache between tests.

## What to assert

- Assert on visible text and roles: `screen.getByRole("button", { name: /dismiss/i })`, `getByText("Awaiting human review")`. Do not assert on colors or class names.
- Status and priority tests check the label text exists (NFR-11).
- Provenance tests render each variant and check the exact label text and that the variants differ.
- Review controls: dismiss without a reason shows a validation message and does not call the API; buttons are disabled for `open`, `pending_analysis`, and `analyzing`.
- Error tests: have MSW return `application/problem+json` and check the UI shows the `detail` in place.

## Property tests (fast-check)

```ts
import fc from "fast-check";

test("display and video coordinates round trip", () => {
  fc.assert(fc.property(
    fc.integer({ min: 16, max: 4096 }), fc.integer({ min: 16, max: 4096 }),
    fc.integer({ min: 50, max: 3000 }), fc.integer({ min: 50, max: 3000 }),
    fc.double({ min: 0, max: 1, noNaN: true }), fc.double({ min: 0, max: 1, noNaN: true }),
    (vw, vh, bw, bh, nx, ny) => {
      const fit = fitContain(vw, vh, bw, bh);
      const p = normalizedToVideo(nx, ny, vw, vh);
      const d = videoToDisplay(p.x, p.y, fit);
      const back = displayToVideo(d.x, d.y, fit);
      expect(back.x).toBeCloseTo(p.x, 6);
      expect(back.y).toBeCloseTo(p.y, 6);
    },
  ));
});
```

Other properties: `mergeEvents` never duplicates a sequence and always sorts; `latestFrameAtOrBefore` matches a linear scan; merging a page twice is idempotent.

## Polling tests

```ts
vi.useFakeTimers();
renderWithClient(<EventTimeline sessionId="ses_x" runId="run_x" />);
await vi.advanceTimersByTimeAsync(1000);      // one poll
```

- With the MSW simulated run driven by `Date.now()`, move time with `vi.setSystemTime`.
- Assert polling stops: after the mocked status is `completed`, advance time and check no new requests were made (count handler calls).
- Restore with `vi.useRealTimers()` in `afterEach`.

## Canvas and video in jsdom

jsdom does not implement canvas drawing or video playback. Keep logic in pure functions (geometry, frame lookup, label placement) and test those. For components, mock `HTMLCanvasElement.prototype.getContext` to a stub and `HTMLMediaElement.prototype.play/pause`, or test only that the right props and callbacks are wired. Do not try to assert pixels.

## Accessibility checks (optional but cheap)

Add `vitest-axe` (pin the version) for a few key components: badges, the review panel, the zone rules form. Treat results as a smoke test. Passing automated checks does not prove WCAG conformance; contrast and keyboard flow still need a manual pass.

## Copy lint

One test reads the text of files under `features/` and `components/` and fails on any term from the prohibited list (copied from `backend/src/llm/prohibited_terms.py` into a JSON file under `frontend/` by agreement with the backend owner), minus an allowlist of fixed sentences that negate the terms. This catches accidental words like "threat" in labels and mock data.

## Playwright end-to-end

Goal: the DEMO_SCENARIOS walkthrough runs unattended and is stable enough to pass 10 times in a row.

`playwright.config.ts` essentials:

```ts
export default defineConfig({
  testDir: "./e2e",
  timeout: 6 * 60_000,              // analysis takes minutes on CPU
  expect: { timeout: 15_000 },
  retries: 0,                       // retries hide flakes
  use: { baseURL: "http://127.0.0.1:3000", trace: "retain-on-failure" },
});
```

Flow (one test, steps labeled with `test.step`):

1. Create a session (name, camera ID, location).
2. Upload the demo clip with `setInputFiles`. Path from `DEMO_CLIP_PATH` (the video is not in the repo). Skip with a clear message if unset.
3. Apply the `warehouse-demo` preset. Check the zone appears.
4. Start analysis. Wait for the progress bar to finish: `await expect(page.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "100")`.
5. Wait for one incident with "Awaiting human review" and "Review priority: Medium".
6. Open it. Check the timeline, evidence frames, rules triggered, the disclaimer, and the authorization uncertainty.
7. Acknowledge with a note. Check it appears labeled "Human decision".
8. Re-run with a 60 s threshold. Check no new incident appears.

Rules:

- Run against the real stack with `LLM_ENABLED=false` so text is deterministic.
- Locate by role and label, not CSS selectors.
- Wait on UI conditions (`expect(...).toBeVisible()`), not fixed sleeps.
- Flake check before recording the demo: `npx playwright test --repeat-each=10`. Any failure means fix the cause.
- Keep traces for failures only.

## Pitfalls

- Plain `vitest` in a script or hook (watch mode never exits).
- Shared `QueryClient` between tests.
- Tests that pass because MSW returned a fixture that no longer matches the contract. Fixtures are typed with generated types, so type errors surface drift.
- Asserting on color classes instead of labels.

## v0.2 additions

- **Banner tests:** render the layout with a mocked active alert and navigate between two routes. The banner stays. It announces once per new alert ID. Acknowledging shows a Human decision and does not change the displayed incident status.
- **Sound:** off by default. "Enable sound" persists the choice. No audio plays before a user click. Mock `HTMLMediaElement.prototype.play`.
- **Sources:** Create button disabled without the authorization checkbox. The URL input is a password field. No component renders a full URL (assert on the DOM text). A `401` triggers the login redirect once.
- **Live image:** fake timers and MSW. Object URLs are revoked (spy on `URL.revokeObjectURL`). Polling pauses when `document.visibilityState` is `hidden` (dispatch `visibilitychange`). A `409 live-not-active` shows the idle state.
- **Legend and labels:** toggles filter rows. Unavailable detectors render disabled with a reason. Every group has a text label.
- **Copy lint:** read the strings under `features/` and `components/` and fail on any prohibited term, including the added ones (`armed`, `gunman`, `shooter`, `attacker`, `assailant`, `perpetrator`, `terrorist`), minus an allowlist of sentences that negate them.
- **Playwright expanded flow (optional):** with scripted detections, a candidate raises an alert, the operator opens it, reads the verification card, and acknowledges. Check the banner text equals the API message. Never use real weapons or alarming footage in tests.
- **Live e2e:** use the `rtsp-sim` profile if available, otherwise skip with a clear message.
