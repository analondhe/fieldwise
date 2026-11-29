# 0017: Source check rules — the value must come from its source text

Date: 2026-11-28 · Status: accepted · Builds on: [0004](0004-native-pdf-plus-local-text-layer.md), [0005](0005-deterministic-statuses.md), [0016](0016-model-copies-raw-code-normalizes.md)

## Context
The spec's source check confirms that a value's quoted source text exists in the PDF's text layer. On its own that leaves a gap: a model can quote real text but return a value that is not in it (value `999.00`, source text `Total $ 279.84`), and the value would be `verified` — the confident-wrong case the project exists to prevent. The model also sometimes reports the wrong page.

## Decision
A value that passes the type check is `verified` only if both hold; otherwise it is `unverified`, with the reason in `status_detail`:
1. **Source text in document.** The source text is found in the text layer of the reported page, or, failing that, of any page (first match wins).
2. **Value in source text.** The value as printed (the original model value) appears within the source text. For list of text, each item must appear somewhere in the document text instead, because one source span rarely covers every item.

Matching is normalized: Unicode NFKC, case-folded, and only letters and digits are compared (whitespace and punctuation are ignored), so `$ 279.84` matches `$279.84` and text-layer spacing quirks don't matter.

- **Wrong page:** results show the page where the source text was actually found. The model's reported page is kept as `original_page` and noted in `status_detail`.
- **No text layer:** a page with no extractable text (a scan) cannot be checked; values sourced from it are `unverified` unless the text is found on another page.

## Consequences
- `verified` now means "the value is literally in a span that is literally in the document" — much harder to get by accident.
- Correct values whose printed form is not in their source span (e.g. the model normalized despite instructions) are `unverified` and go to review.
- Very short source texts and values (e.g. `1`) can still match by coincidence; the eval's confident-wrong count (ticket 10) measures whether this matters in practice.
- Checkbox glyphs often have no text in the text layer, so such boolean values may stay `unverified`.
