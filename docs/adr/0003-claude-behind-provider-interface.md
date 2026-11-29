# 0003: Claude behind a provider-agnostic model interface

Date: 2026-11-27 · Status: accepted · Amended by: [0018](0018-openrouter-provider-for-open-models.md) (OpenRouter as a second provider)

## Context
Claude handles text and vision PDFs natively. Building a multi-provider abstraction (e.g. LiteLLM) up front costs time.

## Decision
Use Claude only in v1, behind a small interface owned by Fieldwise: given a PDF and a set of field definitions, return per-field value, page, source text, and token usage. Default model Claude Sonnet 5.5; configurable via environment variable (e.g. Haiku 5.5 for cost comparison).

## Consequences
- Tests substitute a fake implementation at this one seam.
- Another provider can be added later without API changes.

## Implementation notes
- 2026-11-28: the Claude client constrains output with structured outputs (`output_config.format`, a strict JSON schema built from the runtime schema). Forced tool choice is not available on current Claude models. Refusals fall back server-side (`fallbacks: "default"`) on models that support it.
