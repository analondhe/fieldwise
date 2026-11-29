# 04: Single automatic retry for flagged fields

**What to build:** After the first extraction and checks, any field that is not `verified` is retried once with a call that asks only for those fields. The retry results are re-checked and replace the originals if better. The user can see which fields were retried.

**Blocked by:** 03

**Status:** done (2026-11-29)

- [x] Exactly one retry call per document, only when at least one field is not `verified`
- [x] The retry requests only the non-verified fields
- [x] Retried values are re-checked; the final status reflects the post-retry result
- [x] A `retried` flag is persisted and shown in results
- [x] API tests (fake model) cover: retry fixes a field; retry does not fix it; no retry when all verified; model call count is as expected

**Notes (2026-11-29):**
- Owner decision ([ADR 0019](../../../docs/adr/0019-retry-with-reasons.md)): the retry call is told why each field failed (code-generated reason + a fixed instruction per status). A retried value replaces the original only if its status ranks higher; ties keep the original. A failed retry call keeps the first results.
- Model client interface: `extract(document, schema, hints=None)`; shared prompt in `model_client/prompt.py`. The fake accepts several scripted responses per document (`fake.script(name, first, retry)`) and records hints.
- Results add `retried`; migration 3. UI shows a "Retried" mark.
- Live finding: Qwen reads page images, so it can't know the PDF text-layer order; "label + value" quotes across lines failed the source check, and the retry repeated them. Asking for quotes from a single line (main prompt and retry hint) fixed it: the sample invoice went from 3/6 to 6/6 verified on the first call.
- Tests: `api/tests/test_retry.py` (149 tests in total).
