# Test fixtures

Real PDFs, so the text layer and source check run against real documents (ADR 0011).

| File | Source | Pages | Notes |
|---|---|---|---|
| `azure_interior_invoice.pdf` | [invoice2data](https://github.com/invoice-x/invoice2data) `tests/compare/AzureInterior.pdf` (MIT) | 1 | Fictional company (Odoo demo data). |
| `qualityhosting_invoice_2_pages.pdf` | invoice2data `tests/compare/QualityHosting.pdf` (MIT) | 2 | German; `Total EUR 34,73` appears only on page 2. |
| `azure_interior_invoice_scanned.pdf` | Generated from `azure_interior_invoice.pdf` | 1 | Page rendered to a 150 dpi grayscale image: no text layer, like a scan. |
