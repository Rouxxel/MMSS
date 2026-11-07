---
name: mmss-api-client
description: "How to build the MMSS frontend data layer. Use when generating API types from contracts/openapi.json with openapi-typescript, writing the typed fetch client, Zod response schemas, problem+json ApiError handling, TanStack Query hooks, polling with refetchInterval, merging events by sequence, upload progress, or MSW mock handlers that simulate an analysis run."
---

# Frontend API layer in MMSS

Endpoints: `documentation/technical/API.md`. Polling rules: `.kiro/specs/mmss-frontend/design.md`. Standards: `.kiro/steering/coding-standards.md` (generated types only, Zod at the boundary).

## Types come from the contract

```text
npm run gen:api   ->   npx openapi-typescript ../contracts/openapi.json -o lib/api/schema.ts
```

```ts
import type { components } from "@/lib/api/schema";
export type Session = components["schemas"]["Session"];
export type Incident = components["schemas"]["Incident"];
```

- Never edit `schema.ts` by hand. Regenerate after pulling any change to `contracts/openapi.json`, then fix type errors.
- Commit `schema.ts`. The Docker build context is `frontend/` only and cannot see `../contracts`.
- "Do not hand-write API types" means the shapes. Zod schemas below are runtime validators, and they must be checked against the generated types.

## Zod at the boundary

Write one Zod schema per response the UI uses, and tie it to the generated type so the compiler flags drift:

```ts
import { z } from "zod";
import type { components } from "./schema";

type Session = components["schemas"]["Session"];

export const SessionSchema: z.ZodType<Session> = z.object({
  schema_version: z.literal("1.0"),
  session_id: z.string(),
  name: z.string(),
  camera_id: z.string(),
  location: z.string(),
  status: z.enum(["created", "video_uploaded", "ready", "processing", "completed", "failed"]),
  // ...every field in the generated type
});
```

- The annotation checks that the parsed output is assignable to the generated type. It does not catch a field the schema forgot to require, so keep a fixture test that parses a full example from `mocks/fixtures`.
- Unknown enum values must fail parsing. That is the point.
- Use `.safeParse` in the client and turn failures into `ApiError` with type `invalid-response`.

## Client and ApiError

```ts
export class ApiError extends Error {
  constructor(
    public status: number,
    public type: string,        // last path segment, for example "video-invalid"
    public title: string,
    public detail: string,
    public errors: unknown[] = [],
  ) { super(detail || title); }
}

async function toApiError(res: Response): Promise<ApiError> {
  const ct = res.headers.get("content-type") ?? "";
  if (ct.includes("application/problem+json")) {
    const body = await res.json().catch(() => null);
    const p = ProblemSchema.safeParse(body);
    if (p.success) {
      return new ApiError(res.status, p.data.type.split("/").pop() ?? "internal",
                          p.data.title, p.data.detail ?? "", p.data.errors ?? []);
    }
  }
  return new ApiError(res.status, "internal", res.statusText, "Unexpected response");
}

export async function apiFetch<T>(path: string, schema: z.ZodType<T>, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { headers: { Accept: "application/json" }, ...init });
  if (!res.ok) throw await toApiError(res);
  if (res.status === 204) return undefined as T;
  const parsed = schema.safeParse(await res.json());
  if (!parsed.success) throw new ApiError(502, "invalid-response", "Invalid response", parsed.error.message);
  return parsed.data;
}
```

Map error types to user messages in one table (`lib/api/error-messages.ts`) using the types from `API.md` section 3. Show `detail` as secondary text. Never show a stack trace or raw JSON.

## Upload with progress

`fetch` has no upload progress. Use `XMLHttpRequest` for the video upload:

```ts
export function uploadVideo(sessionId: string, file: File, onProgress: (pct: number) => void) {
  return new Promise<Video>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/sessions/${sessionId}/video`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress((e.loaded / e.total) * 100);
    xhr.onload = async () => {
      if (xhr.status === 201) return resolve(VideoSchema.parse(JSON.parse(xhr.responseText)));
      reject(await toApiErrorFromXhr(xhr));       // same problem+json mapping
    };
    xhr.onerror = () => reject(new ApiError(0, "network", "Network error", "The upload did not finish."));
    const body = new FormData();
    body.append("file", file);
    xhr.send(body);
  });
}
```

Check the proxy size behavior in F4 (see `mmss-nextjs-app`). Validate extension and size on the client first for a fast error, but keep the server as the authority.

## TanStack Query (v5 object syntax)

Query key factory in one file:

```ts
export const qk = {
  sessions: () => ["sessions"] as const,
  session: (id: string) => ["sessions", id] as const,
  status: (id: string, runId?: string) => ["status", id, runId ?? "latest"] as const,
  events: (id: string, runId?: string) => ["events", id, runId ?? "latest"] as const,
  incidents: (filters: object) => ["incidents", filters] as const,
  incident: (id: string) => ["incident", id] as const,
};
```

Polling stops when work is done:

```ts
const ACTIVE = new Set(["queued", "processing", "investigating"]);

export function useRunStatus(sessionId: string, runId?: string) {
  return useQuery({
    queryKey: qk.status(sessionId, runId),
    queryFn: () => getStatus(sessionId, runId),
    refetchInterval: (query) => (ACTIVE.has(query.state.data?.status ?? "") ? 1000 : false),
  });
}
```

- Polling pauses when the tab is hidden by default. Keep that default.
- When the status flips from active to finished, run one last events and incidents fetch (`invalidateQueries`) so the final items are not missed.
- Mutations call `invalidateQueries` for the affected keys in `onSuccess`.
- Set `retry: false` for 4xx problems in the client default. Retry network errors once.

Events accumulate with an `after_sequence` cursor. Keep the merge pure so it can be tested:

```ts
export type EventsState = { items: Event[]; lastSequence: number };

export function mergeEvents(prev: EventsState, page: { items: Event[]; last_sequence: number }): EventsState {
  const seen = new Set(prev.items.map((e) => e.sequence));
  const items = [...prev.items, ...page.items.filter((e) => !seen.has(e.sequence))]
    .sort((a, b) => a.sequence - b.sequence);
  return { items, lastSequence: Math.max(prev.lastSequence, page.last_sequence) };
}

export function useEvents(sessionId: string, runId: string | undefined, active: boolean) {
  const qc = useQueryClient();
  const key = qk.events(sessionId, runId);
  return useQuery({
    queryKey: key,
    queryFn: async () => {
      const prev = qc.getQueryData<EventsState>(key) ?? { items: [], lastSequence: 0 };
      return mergeEvents(prev, await getEvents(sessionId, runId, prev.lastSequence));
    },
    refetchInterval: active ? 1000 : false,
  });
}
```

Changing the run changes the key, so the cache starts empty for that run. If the API returns the page limit (200), fetch again on the next tick until a page is shorter.

## MSW mocks (v2 API)

Use mocks to build every screen before the real endpoint exists.

```ts
import { http, HttpResponse } from "msw";

export const handlers = [
  http.get("/api/sessions", () => HttpResponse.json({ items: [sessionSummary], next_cursor: null })),
  http.get("/api/sessions/:id/status", ({ params }) => HttpResponse.json(simulatedStatus(params.id as string))),
];
```

- Browser: `setupWorker(...handlers)` from `msw/browser`, started in a client provider only when `process.env.NEXT_PUBLIC_API_MOCKS === "true"`. Create `public/mockServiceWorker.js` with `npx msw init public/ --save`.
- Tests: `setupServer(...handlers)` from `msw/node`.
- Simulate a run from elapsed time, not timers. Store `startedAt` when `POST /analyze` is handled. On each poll compute `progress = clamp((Date.now() - startedAt) / DURATION)`, return events whose timestamps are below the simulated position, and move the incident through `open`, `pending_analysis`, `analyzing`, `awaiting_human_review` at fixed progress points. Tests then control time with `vi.setSystemTime`.
- Fixtures: build them from the warehouse demo (`documentation/product/DEMO_SCENARIOS.md`) and type them with the generated types. Add a test that every fixture passes its Zod schema.
- Mocks must return `application/problem+json` for error cases (`HttpResponse.json(body, { status: 422, headers: { "Content-Type": "application/problem+json" } })`).

## Pitfalls

- Parsing responses with `as Session` instead of a schema.
- Reading `process.env.NEXT_PUBLIC_*` in server-only code and expecting runtime changes.
- Polling forever because the stop condition checks a field that is undefined while loading.
- Letting a mock drift from the real contract. When `schema.ts` changes, fixtures fail type checking. Fix them in the same commit.

## v0.2 additions

See also `mmss-live-alerts-ui`.

- **Auth:** the API client sends requests with `credentials: "same-origin"` (the default for same-origin fetch). On a `401` / `auth-required` response, clear the query cache and route to `/login`. Do not loop on the login request itself. Never keep the access token in JavaScript state after posting it.
- **New hooks:** `useDetectors` (`/api/detectors`), `useActiveAlerts` (poll every 2 s), `useAlerts(filters)`, `useAckAlert`, `useSources`, `useCreateSource`, `useTestSource`, `useLiveStatus` (1 s while a live run is active).
- **Live frame:** fetch `/api/sessions/{id}/live/frame` as a blob and show it through an object URL. Revoke the old URL each time. Chain requests (wait for the response before scheduling the next) and pause when the tab is hidden.
- **Zod:** schemas for `Source`, `Verification`, `Alert`, `Detector`, and the extended `Detection` (`object_group`, `class_name`, `attached_to`, `overlaps_track_id`) and `Event` (`class_name`, `captured_at`). Keep the `z.ZodType<Generated>` annotation so drift fails type checking. Unknown `class_name` or enum values must fail parsing.
- **Query keys** add `alerts(filters)`, `sources`, `liveStatus(sessionId)`, `detectors`.
- **Error messages** for the new problem types: `auth-required`, `live-disabled`, `live-active`, `live-not-active`, `source-authorization-required`, `source-unreachable`, `source-in-use`, `detector-unavailable`, `redaction-unavailable`. Show `detail`. Never show a raw URL.
- **MSW:** add handlers for sources, alerts, live status and frame, detectors, and auth. Simulate a source going `degraded`, a new alert appearing after N seconds, and a verification moving from `unavailable` to `inconclusive`.
- **Events filter** accepts `object_group`.
