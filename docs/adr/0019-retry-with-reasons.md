# 0019: One retry per document, told why each field failed

Date: 2026-11-29 · Status: accepted · Builds on: [0005](0005-deterministic-statuses.md), [0017](0017-source-check-rules.md)

## Context
ADR 0005 retries non-verified fields once. A blind retry often repeats the same mistake. The first live run (Qwen via OpenRouter, ADR 0018) showed a typical case: correct dates quoted as "Invoice Date: 03/20/2023", a span that is not continuous in the PDF's text layer, so the source check could not verify them.

## Decision
- After the first extraction and checks, if any field is not `verified`, make **exactly one** more model call for that document, asking **only** for those fields (a runtime schema built from just those definitions).
- **The retry is told why.** For each field, the call includes the code-generated reason from its check (e.g. "The source text was not found in the document", "“03/04/2023” is ambiguous") plus a fixed instruction for that status:
  - `unverified`: quote a short span from one single line that contains the value (only the value's line if the label is elsewhere);
  - `invalid`: copy the value exactly as printed;
  - `missing`: look again, and return null if the document truly doesn't contain it.
- Retry answers go through the same output filter and checks. A retried value **replaces the original only if its status is better** (verified > unverified > invalid > missing). On a tie the original stays.
- Every field asked for in a completed retry call is flagged `retried`, whether or not it improved.
- If the retry call fails (API error, malformed output), the first results stand and the document is still `done`; no field is flagged `retried`.
- Token usage of both calls is added together.

Table fields ([0022](0022-table-fields.md)): a retried table also wins on a tie in status if more of its cells are verified.

## Consequences
- Statuses still come only from code: a hint can help the model find the right quote, but it can't make a value `verified` on its own.
- At most two model calls per document; documents with everything verified cost one call.
- Fields that are genuinely absent from the document (optional and `missing`) still trigger the retry, which costs a second call for many documents. Revisit if the eval shows it isn't worth it.

## Live result (2026-11-29, Qwen3.8-27B via OpenRouter)
The first version of the hint ("quote one continuous span") did not help: a model reading page images can't see the text layer's order, so it repeated "Invoice Date: 03/20/2023". Asking for a span from a single line, in both the main instructions and the hint, made the sample invoice 6/6 verified on the first call (previously 3/6), with no retry needed. On the 2-page German invoice the retry ran but didn't fix an expanded abbreviation ("Rechnungsnummer" for "Rechnungsnr.") or a German month name, so those stayed flagged.
