# 0002: Any-document scope with user-defined fields

Date: 2026-11-27 · Status: accepted

## Context
An invoice-only product would allow strong domain checks (line items sum to total, unique invoice numbers). A generic product lets users extract from any PDF but loses domain-specific validation.

## Decision
v1 supports any PDF. Users define their own fields (name, type, description, required, pattern, allowed values). Validation is generic: type/constraint checks and the source check (see 0004). Cross-field rules and invoice-specific validation are deferred to v2.

## Consequences
- Broader appeal; one tool covers invoices, receipts, forms.
- Weaker validation for any single document type; the source check carries most of the trust burden.
- The eval set must span multiple document types.
