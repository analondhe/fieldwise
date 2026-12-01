# Eval set

Ten hand-labeled PDFs used to measure extraction quality with the real model ([ADR 0024](../docs/adr/0024-eval-harness.md)). The labels and field definitions are in [`golden.yaml`](golden.yaml); results of past runs are in [`results/`](results/); findings are summarized in [docs/evals.md](../docs/evals.md).

```bash
cd api
uv run fieldwise-eval run                          # configured provider/model (reads ../.env); costs money
uv run fieldwise-eval run --reasoning-effort ""    # OpenRouter: thinking on
uv run fieldwise-eval run --only irs_w9,nist_srm_2387
uv run fieldwise-eval compare ../evals/results/A.json ../evals/results/B.json
```

To also trace the eval in MLflow (with `docker compose up` running), prefix the command with `FIELDWISE_MLFLOW_TRACKING_URI=http://localhost:5001 FIELDWISE_MLFLOW_EXPERIMENT=fieldwise-eval`.

## Documents

All are public domain, MIT-licensed, or fictional documents generated for this project. None contains a real person's data.

| ID | File | Kind | Source | Licence |
|---|---|---|---|---|
| `azure_invoice` | `api/tests/fixtures/azure_interior_invoice.pdf` | invoice, line items | [invoice2data](https://github.com/invoice-x/invoice2data) | MIT; fictional Odoo demo data |
| `azure_invoice_scanned` | `api/tests/fixtures/azure_interior_invoice_scanned.pdf` | scanned invoice (no text layer) | rendered from the invoice above | MIT |
| `musterhosting_invoice` | `api/tests/fixtures/musterhosting_invoice_2_pages.pdf` | German invoice, 2 pages | `api/tests/fixtures/make_musterhosting_invoice.py` | fictional |
| `brightside_receipt` | `documents/brightside_receipt.pdf` | receipt | `documents/make_documents.py` | fictional |
| `energie_exemple_bill` | `documents/energie_exemple_facture.pdf` | French electricity bill | `documents/make_documents.py` | fictional |
| `northwind_statement` | `documents/northwind_statement.pdf` | bank statement, transactions | `documents/make_documents.py` | fictional |
| `maple_court_lease` | `documents/maple_court_lease.pdf` | lease summary, 2 pages | `documents/make_documents.py` | fictional |
| `irs_w9` | `documents/irs_form_w9_rev_2024.pdf` | blank tax form, 6 pages | [irs.gov](https://www.irs.gov/pub/irs-pdf/fw9.pdf), downloaded 2026-12-01 | US government work, public domain |
| `irs_w4` | `documents/irs_form_w4_2026.pdf` | blank tax form, 5 pages | [irs.gov](https://www.irs.gov/pub/irs-pdf/fw4.pdf), downloaded 2026-12-01 | US government work, public domain |
| `nist_srm_2387` | `documents/nist_srm_2387_certificate.pdf` | certificate of analysis, 8 pages, tables | [NIST](https://tsapps.nist.gov/srmext/certificates/2387.pdf), downloaded 2026-12-01 | US government work, public domain |

Five documents have a table field; together they cover every field type, English, German, and French, a scan, multi-page documents with values on later pages, and fields that are absent (the right answer is `missing`).

Regenerate the fictional documents with `uv run --with reportlab python ../evals/documents/make_documents.py` (from `api/`). If you change a document or a label, the old results are no longer comparable: note it in `docs/evals.md`.
