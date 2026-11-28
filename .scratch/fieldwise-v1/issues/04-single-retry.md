# 04: Single automatic retry for flagged fields

**What to build:** After the first extraction and checks, any field that is not `verified` is retried once with a call that asks only for those fields. The retry results are re-checked and replace the originals if better. The user can see which fields were retried.

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] Exactly one retry call per document, only when at least one field is not `verified`
- [ ] The retry requests only the non-verified fields
- [ ] Retried values are re-checked; the final status reflects the post-retry result
- [ ] A `retried` flag is persisted and shown in results
- [ ] API tests (fake model) cover: retry fixes a field; retry does not fix it; no retry when all verified; model call count is as expected
