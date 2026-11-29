# 0016: The model copies values as printed; code parses and normalizes them

Date: 2026-11-28 · Status: accepted

## Context
Typed fields (number, money, date, boolean, list of text) need normalized values (money → decimal, date → ISO 8601). Either the model returns normalized values and code validates them, or the model copies the value exactly as printed and code does all parsing. The model could resolve ambiguous formats from context (US vs European dates and numbers); code cannot, but code is deterministic and testable.

## Decision
The runtime schema asks the model for each value **as printed in the document** (a string; an array of strings for list of text). The type check in code parses and normalizes it. The raw string is kept as the original model value.

Code never guesses. A value that has two plausible readings gets status `invalid` with a reason, and the user resolves it at review:
- **Dates:** ISO (`2023-03-20`), English month names (`20 Mar 2023`, `March 20, 2023`), and numeric day/month/year where the order is unambiguous (`03/20/2023` → March 20, because 20 > 12). `03/04/2023` is invalid ("ambiguous date"). Two-digit years pivot at 69 (`23` → 2023, `85` → 1985).
- **Numbers and money:** currency symbols/codes, spaces, `%` (number only), and signs (`-`, parentheses) are handled. With both `,` and `.`, the last one is the decimal mark. A separator repeated in groups of three is a thousands separator. A single `,` or `.` followed by exactly three digits (`1,234`, `1.234`) is invalid ("ambiguous separator"); otherwise it is the decimal mark (`279.84`, `12,5`).
- **Booleans:** yes/no, true/false, y/n, checked/unchecked, x, ✓/☑/☐ and similar; anything else is invalid.

## Consequences
- Normalization is deterministic and fully covered by API tests.
- Some correct values are flagged `invalid` (mainly ambiguous dates and `1,234`-style amounts). That is the price of never silently guessing; it also keeps confident-wrong values out.
- A per-field format hint (e.g. day-first dates) can be added later without changing this rule.
