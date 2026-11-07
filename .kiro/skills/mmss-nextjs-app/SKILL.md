---
name: mmss-nextjs-app
description: "How to structure and configure the MMSS Next.js frontend. Use when scaffolding the app, adding a route, deciding between server and client components, configuring next.config rewrites to the FastAPI backend, handling large video uploads and Range streaming through the proxy, writing the frontend Dockerfile, setting environment variables, or disabling telemetry and third-party requests."
---

# Next.js app in MMSS

Routes and screens: `documentation/technical/ARCHITECTURE.md` section 10. Task list: `.kiro/specs/mmss-frontend/tasks.md`. Check the installed Next.js version first (`npm ls next`). Notes below assume the App Router.

## Setup

- `npx create-next-app@latest frontend` with TypeScript, ESLint, Tailwind, App Router, no `src/` directory (the plan uses `app/` at the top level). Commit `package-lock.json`.
- `tsconfig.json`: `"strict": true`. No `any` without a comment saying why.
- Scripts: `dev`, `build`, `start`, `lint`, `typecheck` (`tsc --noEmit`), `test` (`vitest --run`), `gen:api` (see `mmss-api-client`), `e2e` (`playwright test`).
- Pin exact dependency versions (no `^`) in `package.json` before the M0 milestone, matching the pinning rule in the coding standards.

## Layout

```text
frontend/
  app/                       routes only: page.tsx, layout.tsx, loading.tsx, error.tsx
  components/ui/             shadcn
  components/                shared pieces (ProvenanceBadge, PriorityBadge, StatusBadge, TimeDisplay, AppNav)
  features/<area>/           the real UI per area: components, hooks, helpers
  lib/api/                   generated types, client, Zod schemas, query hooks
  lib/geometry.ts            coordinate transforms
  mocks/  e2e/  public/
```

Keep route files tiny. A `page.tsx` renders one feature component.

## Server vs client components

- The workspace, player, overlay, zone editor, polling lists, and forms are client components (`"use client"`). They use hooks, refs, `<video>`, and `<canvas>`.
- Server components are only static shells: layouts, headings, navigation frames.
- Dynamic route params: in server components `params` is a promise in recent Next versions (`const { sessionId } = await params`). In client components use `useParams()`.
- Do not use Server Actions for uploads. They have a small default body limit and add nothing here.
- Fetch data in client components through TanStack Query, not in server components. The backend is a separate service reached through the proxy.

## Talking to the backend

`next.config.ts`:

```ts
import type { NextConfig } from "next";

const API_ORIGIN = process.env.API_ORIGIN ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_ORIGIN}/api/:path*` }];
  },
};
export default nextConfig;
```

- The browser only ever calls `/api/*` on its own origin. No CORS setup in the default deployment.
- Resolve `API_ORIGIN` before `next build`. In Docker, pass it as a build `ARG` and set it as `ENV`. For local development put it in `.env.local` (`API_ORIGIN=http://localhost:8000`).
- Backend paths in `contracts/openapi.json` already start with `/api`, so the client does not add a prefix.

### Large uploads and video streaming through the proxy (test this in F4)

Videos can be 500 MB, and the player needs Range requests. Next.js documents a default of 10 MB for the request body it buffers when a proxy layer is involved (`experimental.proxyClientMaxBodySize`). I could not confirm whether plain `rewrites()` hit that limit, so treat it as unverified and test early:

1. Upload a file of at least 100 MB through `http://localhost:3000/api/sessions/{id}/video` and compare the stored size with the original.
2. Seek in the player and confirm the backend logs `Range` requests and replies `206`.
3. If the upload is truncated or fails, try `experimental: { proxyClientMaxBodySize: "600mb" }` in `next.config.ts`.
4. If that is not enough, upload straight to the API origin. Add `NEXT_PUBLIC_API_DIRECT_ORIGIN` (default `http://127.0.0.1:8000`), ask the backend owner to set `CORS_ORIGINS=http://localhost:3000` and enable CORS middleware, and use it for the upload request only.

Record the result in the F4 task notes. The backend owner needs to know if CORS is required.

## Environment variables

| Variable | Where | Purpose |
| --- | --- | --- |
| `API_ORIGIN` | build and dev server | rewrite destination |
| `NEXT_PUBLIC_API_MOCKS` | build and dev server | `true` turns on MSW mocks |
| `NEXT_PUBLIC_API_DIRECT_ORIGIN` | build | only if direct upload is needed |
| `NEXT_TELEMETRY_DISABLED` | build and runtime | set to `1` |

`NEXT_PUBLIC_*` values are inlined at build time. Changing them needs a rebuild. Never put secrets in them.

## No telemetry, no third-party requests

- Set `NEXT_TELEMETRY_DISABLED=1` in `.env`, the Dockerfile, and the dev script. Next.js collects anonymous telemetry by default, and the project forbids telemetry.
- `next/font/google` downloads fonts at build time and self-hosts them. That needs network during build. For an offline-safe build use `next/font/local` with a font file in the repo, or system fonts.
- No analytics scripts, no CDN links, no remote images. All assets come from `public/` or the bundle.

## Dockerfile (standalone output)

```dockerfile
FROM node:24-slim AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:24-slim AS build
WORKDIR /app
ARG API_ORIGIN=http://api:8000
ENV API_ORIGIN=$API_ORIGIN NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:24-slim AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
```

- The build context is `frontend/` only, so `contracts/openapi.json` is not available in Docker. Commit the generated `lib/api/schema.ts` so the image build does not need to run `gen:api`.
- Confirm `server.js` exists under `.next/standalone` for your Next version. Adjust the copy paths if the layout differs.
- Add `frontend/.dockerignore` with `node_modules`, `.next`, `e2e`, `coverage`.
- Publish the port as `127.0.0.1:3000:3000` in the root Compose file (backend owner edits that file).

## Loading, error, and empty states

- Add `loading.tsx` and `error.tsx` to route segments that fetch.
- Inside features, use one small `QueryState` wrapper that renders loading, error (with the problem `detail`), empty, or children. Every screen needs all four (Requirement 12.1).
- Show errors in place, not only as toasts.

## Pitfalls

- Reading `window` or `document` during server render. Guard with effects or keep the code in client components.
- Putting `"use client"` on a layout and turning the whole tree into client code for no reason.
- Forgetting that `NEXT_PUBLIC_*` is build-time only.
- Letting `next dev` hot reload recreate the `<video>` element and lose playback position. Keep the player in a component that does not remount on parent state changes.

## v0.2 additions

- **Routes added:** `/alerts`, `/sources`, `/login`. The alert banner is mounted once in `app/layout.tsx` (a small client component), so it appears on every route.
- **Cookies:** the access cookie is set by the backend and sent automatically on same-origin requests, including `<img>` requests, through the `/api/*` rewrite. Do not read or write it in JavaScript. Do not use Next.js middleware for auth; the API enforces it and the client redirects on `401`.
- **Live frames and the proxy:** frames are small and frequent. Test that the rewrite does not cache them (the API sends `Cache-Control: no-store`). Fetch with `cache: "no-store"`.
- **Audio asset:** put the alert sound in `public/` (no remote assets).
- **Hidden tabs:** polling hooks check `document.visibilityState` so a background tab does not hammer the API.
- **Env:** `NEXT_PUBLIC_API_MOCKS=true` also mocks live and alert endpoints. Never ship a build with mocks on.
- **Telemetry and fonts:** unchanged. Telemetry off, local or system fonts.
