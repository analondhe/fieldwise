# 0010: Next.js frontend instead of Streamlit

Date: 2026-11-27 · Status: accepted

## Context
Streamlit would be faster to build but looks like a prototype. The review grid is the core interaction and needs a real table component.

## Decision
Next.js (App Router), TypeScript, Tailwind, shadcn/ui, and TanStack Table for the review grid — the same stack as the author's Data Onboarding Agent.

## Consequences
- Production-quality UI suitable for a portfolio.
- More build time than Streamlit; the UI is verified manually in v1.
