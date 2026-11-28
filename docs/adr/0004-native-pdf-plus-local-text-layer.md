# 0004: Send the PDF natively to Claude; extract text locally for the source check

Date: 2026-11-27 · Status: accepted

## Context
Options were: send the PDF to Claude, parse locally and send only text, or both. Local parsing alone struggles with scans and complex layouts; sending only the PDF gives no independent way to check the model's claims.

## Decision
Extraction sends the PDF natively to Claude (text + page images). Separately, pdfplumber extracts per-page text locally, used only for the source check: the model must return verbatim source text per field, and Fieldwise verifies that text exists in the document.

## Consequences
- Scans and complex layouts work without custom parsing code.
- The source check gives cheap, document-agnostic protection against fabricated values.
- Scanned pages have no text layer, so their values can only be `unverified` (OCR deferred).
