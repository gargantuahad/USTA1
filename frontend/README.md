# Usta web app

Next.js 16 (App Router) + TypeScript + Tailwind CSS 4 + shadcn/ui (Base UI). Setup and the
end-to-end tests are described in the [main README](../README.md#frontend).

## Layout (Feature-Sliced Design)

```
src/
  app/        Next.js routes only: params, metadata, and one view per page ([lang]/...)
  views/      page compositions (FSD's "pages" layer; Next reserves src/pages)
  widgets/    big self-contained blocks: header, gig details, order chat
  features/   user actions: order a gig, order actions, favorites, auth forms, create gig
  entities/   business objects: session, gig cards, order status
  shared/     api client and generated types, i18n, ui kit, small libs
  proxy.ts    language prefix redirects (/x -> /ru/x)
```

A layer imports only from layers below it, and slices of one layer don't import each other.
ESLint enforces this (`eslint.config.mjs`).

## Rules of thumb

- **API types are generated.** After a backend change: `python -m scripts.export_openapi` in
  `backend/`, then `npm run api:generate` here. CI fails if either is stale.
- **Data:** public pages (home, search, gig) render on the server with `shared/api/server.ts`
  and no user session. Signed-in pages are client components using `shared/api` (`api`), which
  adds the access token and refreshes it on a 401.
- **Tokens:** the access token lives in memory only; the refresh token is an HttpOnly cookie
  scoped to `/api/v1/auth`. Never store tokens in `localStorage`.
- **Text:** every visible string comes from `shared/i18n/dictionaries` (ru is the source; a unit
  test checks ky and en have the same keys and placeholders).
- **Money** arrives in tyiyn (1/100 som); show it with `formatMoney`, read input with `parseMoney`,
  and label price fields with `currencyUnit`. The currency is `shared/config/market.ts`.
- **Security headers:** `proxy.ts` sends a Content-Security-Policy with a fresh nonce for every
  page (`shared/lib/csp.ts`). Inline scripts, inline event handlers and third-party scripts are
  blocked; a new third-party script or style needs the policy changed first.
- **Server components** must not import values (constants, functions) from `"use client"`
  modules: they arrive as client references. Put shared constants in plain modules.

## Scripts

| | |
|---|---|
| `npm run dev` | development server |
| `npm run lint` / `npm run typecheck` | ESLint (with layer rules) / TypeScript |
| `npm test` | unit tests (Vitest) |
| `npm run test:e2e` | browser tests (Playwright) with accessibility and CSP checks, against a running site and API |
| `npm run lighthouse` | Lighthouse budget for the public pages (set `E2E_BASE_URL`; use a production build) |
| `npm run api:generate` | regenerate `src/shared/api/schema.d.ts` from `openapi.json` |
| `npm run build` | production build |
