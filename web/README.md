# Fieldwise web

Next.js (App Router) + TypeScript + Tailwind + shadcn/ui. Consumes only the public Fieldwise API
([ADR 0001](../docs/adr/0001-api-first.md)): the browser calls `/api/*`, which Next.js rewrites to
`API_URL` ([ADR 0015](../docs/adr/0015-web-proxies-api.md)).

```bash
npm install
API_URL=http://localhost:8000 npm run dev   # http://localhost:3000
npm run lint && npx tsc --noEmit && npm run build
```

With `output: "standalone"` the rewrite target is fixed at build time, so the Docker image takes
`API_URL` as a build argument (set to `http://api:8000` in `docker-compose.yml`).

| Route | Screen |
|---|---|
| `/runs/new` | Upload a PDF and define text fields |
| `/runs/[id]` | Progress (polls every second), then results per field: value, page, source text |
