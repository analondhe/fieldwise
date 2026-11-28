# 11: Demo mode and deployment

**What to build:** A recruiter can open a hosted demo, pick a preloaded sample PDF, and walk through a recorded run: field setup, review grid, and exports, with a clear "recorded run" banner. The demo makes no live model calls. The web app deploys to Vercel and the API to Render or Fly.io.

**Blocked by:** 07, 10

**Status:** ready-for-agent

- [ ] Demo mode flag serves recorded runs for sample PDFs from the eval set
- [ ] "Recorded run" banner shown; upload and live extraction disabled
- [ ] No model API key required or used in demo mode
- [ ] Deployment configuration for Vercel (web) and Render/Fly.io (API)
- [ ] README links to the live demo and documents how to deploy
