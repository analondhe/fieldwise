# 0013: Hosted demo replays recorded runs

Date: 2026-11-27 · Status: accepted

## Context
A public demo with live extraction costs money per use, can be abused, and invites people to upload sensitive documents.

## Decision
Run locally with Docker Compose and your own API key. The hosted demo (web on Vercel, API on Render or Fly.io) runs in demo mode: recorded runs of sample PDFs, a visible "recorded run" banner, uploads and live extraction disabled, no model key configured.

## Consequences
- Zero ongoing API cost; nothing sensitive stored.
- Viewers can't try their own PDFs on the hosted demo.
