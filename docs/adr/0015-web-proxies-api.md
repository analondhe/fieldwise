# 0015: The web app reaches the API through a Next.js rewrite

Date: 2026-11-28 · Status: accepted

## Context
The browser needs to call the API (ADR 0001: public endpoints only). Options: call the API origin directly with CORS enabled on FastAPI, or have Next.js forward requests.

## Decision
The browser calls `/api/*` on the web origin; a Next.js rewrite forwards it to `${API_URL}/*` (`http://api:8000` in Docker Compose). The API does not enable CORS.

## Consequences
- One origin for the browser; no CORS configuration to get wrong.
- The web app still uses only the public API — the rewrite is a transparent pass-through.
- Works unchanged on Vercel with `API_URL` pointing at the hosted API (ticket 11).
- Large uploads pass through the Next.js server; acceptable for ≤20 PDFs.
- The rewrite target is resolved when Next.js builds (`output: "standalone"`), so Docker passes `API_URL` as a build argument.
