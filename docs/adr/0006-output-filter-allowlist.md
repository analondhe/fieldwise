# 0006: Output filter as a deterministic allowlist; confirm before export

Date: 2026-11-27 · Status: accepted

## Context
Models can return extra or unexpected fields. Customers need a guarantee that only what they approved reaches downstream systems.

## Decision
- Keys not in the user's field definitions are discarded at extraction time.
- The user reviews results, may edit values and exclude fields, then explicitly confirms.
- Exports contain only fields that are defined AND selected at confirmation, enforced by code, never by the model.
- Flagged fields the user chose to keep are exported, with their status in lineage.

## Consequences
- Strong, testable guarantee about output contents.
- Export requires a confirmed run.
