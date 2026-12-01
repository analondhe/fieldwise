# Eval results

How well Fieldwise extracts fields, measured with the real model on the [golden set](../evals/README.md): 10 public or fictional PDFs, 156 scored values (fields and table cells). Method: [ADR 0024](adr/0024-eval-harness.md). Full reports, with every wrong value: [`evals/results/`](../evals/results/).

## 2026-12-01: Qwen3.8-27B, thinking off vs on

The owner's choice of comparison (no Claude): does turning Qwen's thinking off, which ADR 0018 made the default because it is much cheaper and faster, cost accuracy?

| Metric | Thinking off (`reasoning: none`, default) | Thinking on (model default) |
|---|---|---|
| Accuracy, strict | 95.5% | 98.7% |
| Accuracy, fuzzy | 95.5% | 98.7% |
| Wrong values | 7 | 2 |
| Caught by the checks (catch rate) | 7 (100%) | 2 (100%) |
| **Confident-wrong** | **0** | **0** |
| `verified` values that are right | 100% | 100% |
| Values `verified` | 125 of 156 | 144 of 156 |
| Failed documents | 0 | 0 |
| Cost per document | $0.0017 | $0.0091 |
| Latency per document, mean | 5.5 s | 12.1 s |

Reports: [thinking off](../evals/results/2026-12-01T1758_qwen-qwen3.8-27b-none.md), [thinking on](../evals/results/2026-12-01T1800_qwen-qwen3.8-27b-model-default.md). Code at commit `d3bd53b` plus the eval harness.

**Headline.** No value was confident-wrong in either run: every wrong value was flagged (`invalid`), so a reviewer who trusts only `verified` values would have made no mistakes. Thinking on is more accurate (2 wrong instead of 7) and leaves fewer values for review (144 verified instead of 125), at about 5× the cost and 2× the latency.

**What went wrong, and why** (checked against each run's MLflow trace)

- **Non-English month names** (both runs): `7. Mai 2014` (German) is `invalid` because the date parser only knows English month names. Both runs first copied the French dates as printed (`3 février 2026`, `1er janvier 2026`, `18 février 2026`), which fail the same way. With thinking off, the retry returned them unchanged. With thinking on, the retry, told the dates couldn't be read, rewrote them as ISO dates: right values, but `unverified`, because a rewritten date isn't in the PDF. Fixing the parser (German and French month names, `1er`) would turn these into `verified` values. This is the open question from ticket 03.
- **`$25,000` is ambiguous** (both runs): the money parser reads `25,000` as either 25 thousand or 25.000 and refuses to guess (ADR 0016), so the value is `invalid`. A currency symbol before the amount, or a locale per document, could settle it.
- **"No pets are allowed" as a boolean** (thinking off): the model copied the whole sentence (`No pets are allowed on the property without written consent.`) instead of `No`, which isn't a yes/no value, so it is `invalid`; the retry returned nothing. Thinking on returned `false`, and it was verified.
- **Row quotes split into cells** (thinking off): on the Azure invoice Qwen quoted each row as its cells joined by line breaks (`[FURN_7777] Office Chair\n1.00 Units\n70.00\n$ 70.00`) instead of the row's single printed line, so no quote was found in the text layer and all 16 cells came back `unverified` (15 of them with correct values). The retry returned no rows, so the first answer was kept. One description was also wrong: it took in the line below (`Beeswax XL Acme beeswax`). Thinking on quoted each row's line and all 16 cells were verified.

**Decision.** Keep thinking off as the default for now: no confident-wrong values, at a fifth of the cost. The parser fixes above should recover most of the difference. Re-run both after them.
