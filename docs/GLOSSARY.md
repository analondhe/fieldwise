# Glossary

Domain terms used across Fieldwise code, docs, and tickets. Use these words consistently.

| Term | Meaning |
|---|---|
| **Run** | One extraction job: a set of uploaded PDFs plus one list of field definitions. States: `pending` → `processing` → `ready_for_review` → `confirmed`. |
| **Document** | One PDF inside a run. States: `pending`, `processing`, `done`, `failed`. |
| **Field definition** | A user-defined field to extract: name, type, description, required flag, optional pattern, optional allowed values. |
| **Field type** | One of: text, number, money, date, boolean, list of text, table. API names: `text`, `number`, `money`, `date`, `boolean`, `list_of_text`, `table`. |
| **Table field** | A field whose value is a list of rows, each row having scalar sub-fields (e.g. line items). No nested tables. |
| **Sub-field** | One column of a table field: a scalar field definition (text, number, money, date, boolean). Shown in the UI as a "column". |
| **Row** | One entry of a table field, with its cells, page, and source text (the row's own line). |
| **Cell** | One sub-field's value in one row. Has its own status; the table's status is the worst counted cell (ADR 0022). |
| **Runtime schema** | The structured-output schema built from a run's field definitions at runtime and passed to the model. |
| **Extracted value** | A field's value for one document, with page, source text, status, and flags. |
| **Source text** | The verbatim text from the PDF that the model says a value came from. |
| **Text layer** | Per-page text extracted locally from the PDF, used only for the source check. |
| **Source check** | Verifying that a value's source text actually appears in the document's text layer, and that the value appears in its source text (ADR 0017). |
| **Type check** | Verifying that a value parses as its field type and meets its constraints; also normalizes it. |
| **Status** | Deterministic trust label per field: `missing`, `invalid`, `unverified`, `verified` (that precedence). |
| **Status detail** | Why a value has its status (e.g. "ambiguous date", "source text not found"), or a note such as a page correction. |
| **Original model value** | The value exactly as the model copied it from the document, before normalization ("as printed"). Likewise, **original page** is the page the model reported. |
| **Retry** | One extra model call per document that asks only for fields that were not `verified`, telling the model why each failed (ADR 0019). A retried value replaces the original only if its status is better. |
| **Lineage** | Where a value came from and what happened to it: page, source text, status, retried, edited, original model value. |
| **Review** | The step where the user inspects results, edits values, and selects fields. |
| **Edit** | A user correction to a value; re-validated with the type check (a valid edit is `unverified`), flagged `edited`, original model value kept, and logged; can be reverted (ADR 0020). |
| **Needs attention** | A cell the reviewer should look at: `invalid`, or not `verified` and not edited. |
| **Field selection** | Which fields the user includes in the output at review time. All fields start included. |
| **Confirmation** | The user's explicit approval that freezes a run and allows export. |
| **Output filter** | Code-enforced allowlist: only fields defined and selected at confirmation are exported. |
| **Export** | A JSON, CSV, or Parquet download generated from stored values of a confirmed run, without re-extraction. |
| **Model client** | The provider-agnostic interface to the extraction model; Claude in production, a fake in tests. |
| **Trace** | MLflow's record of one document's extraction: model calls with prompts, raw answers, tokens and cost, then every check and the retry (ADR 0023). Never holds the PDF. |
| **Usage** | A document's or run's input tokens, output tokens, and cost in USD over all its model calls, the retry included; cost is `null` when the model's price is unknown (ADR 0023). |
| **Golden set** | Hand-labeled PDFs with expected values used by the eval harness (`evals/golden.yaml`). |
| **Eval** | Running the real pipeline on the golden set and measuring quality, cost, and latency. |
| **Confident-wrong** | A value that is wrong but has status `verified` — the most dangerous error class; target is zero. |
| **Catch rate** | Of the wrong values in an eval, the share the checks kept from being `verified` (ADR 0024). |
| **Demo mode** | Hosted mode that replays recorded runs with no live model calls (ADR 0013, 0025). |
| **Recording** | The real model's answers (first call and retry) for one demo sample, replayed in demo mode instead of a model call (ADR 0025). |
