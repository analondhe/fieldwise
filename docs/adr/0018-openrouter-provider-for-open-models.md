# 0018: OpenRouter as a second model provider, for open-weight models (Qwen)

Date: 2026-11-29 · Status: accepted · Amends: [0003](0003-claude-behind-provider-interface.md), [0004](0004-native-pdf-plus-local-text-layer.md)

## Context
ADR 0003 kept v1 on Claude only. The owner has an OpenRouter key and wants to use open-weight models, starting with Qwen, which the [model research note](../research/2026-11-29-pdf-extraction-models.md) found to be the strongest open option for documents (Qwen3.8-27B, Apache-2.0, about $0.06 / $1.96 per 1M tokens, also runnable locally). The model client interface (ADR 0003) was built for exactly this substitution.

## Decision
- A setting chooses the provider: `FIELDWISE_MODEL_PROVIDER=anthropic` (default) or `openrouter`. `FIELDWISE_MODEL` picks the model; the OpenRouter default is `qwen/qwen3.8-27b`. The key is read from `OPENROUTER_API_KEY`.
- **Pages as images.** Qwen does not read PDFs natively, so the OpenRouter client renders each page locally (pypdfium2, 150 dpi, JPEG) and sends the images in order, each preceded by a "Page N" label. We do not use OpenRouter's PDF parsing, which would silently fall back to paid OCR and hide the pages from the model. Documents over a page limit (default 30) fail with a clear error.
- **Same schema, enforced.** The request uses `response_format` with the strict JSON schema from the runtime schema, and provider preferences `require_parameters: true`, so only providers that support structured outputs are used.
- **Privacy.** Provider preferences set `data_collection: "deny"`, so documents only go to providers that don't store or train on them.
- **Thinking off by default.** Qwen3.8 thinks at its highest effort unless told otherwise; copying values doesn't need it. Requests send `reasoning: {effort: "none"}` (setting `FIELDWISE_OPENROUTER_REASONING_EFFORT`, empty = model default). On the sample invoice this cut output tokens from 3,376 to 381 and time from 17 s to 2 s, with the same statuses (2026-11-29). The eval (ticket 10) should confirm accuracy holds.
- Everything after the model call (output filter, type check, source check) is unchanged, so statuses mean the same thing whichever provider extracted the value.

## Consequences
- Extraction can run at a fraction of Claude's price, on open weights that could later run locally.
- Quality may be lower; the source check turns that into more `unverified`/`invalid` values rather than silent errors. The eval harness (ticket 10) will measure it.
- Requests are larger (page images), and long documents hit the page limit.
- No refusal fallback on this path; a refused or failed call marks the document `failed`, as for any model error.
