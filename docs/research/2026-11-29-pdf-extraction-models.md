# Open-weight and OpenRouter models for PDF field extraction

Date: 2026-11-29 · Status: research note (no decision made) · Question: which models could Fieldwise use instead of, or alongside, Claude?

All facts below were read on 2026-11-29 from the primary source linked next to them. Prices and model lists change often, so re-check them before deciding. "Vendor-reported" means the model's maker published the number; "official leaderboard" means the benchmark's maintainers published it.

## 1. What Fieldwise needs, and the two kinds of model

Fieldwise's model client (`api/src/fieldwise/model_client/base.py`) takes a PDF and a runtime schema and returns, for each field, `value`, `page` and `source_text`. Code then runs the type check and the source check (ADR 0016, 0017). A candidate model must:

1. read PDF pages (natively, or as page images that we render ourselves);
2. follow a strict JSON schema (structured outputs);
3. copy text verbatim;
4. handle German and other languages;
5. read scanned pages that have no text layer.

There are two very different kinds of model:

- **General vision-language models (VLMs)** take page images (some also take PDFs) plus instructions and can answer with JSON. They can be **drop-in replacements** for the Claude model client: page images + field list in, `{value, page, source_text}` out.
- **Dedicated OCR / document-parsing models** (PaddleOCR-VL, GLM-OCR, MinerU, olmOCR, Chandra, dots.ocr, DeepSeek-OCR, LightOnOCR, Nanonets-OCR) turn a page into Markdown/HTML text. They do **not** pick fields. Using one means a **two-step pipeline**: OCR model → text → an LLM picks the fields. They are not drop-in model clients. A second use fits Fieldwise better: an OCR model could produce a text layer for scanned pages, so the source check can work on scans. Today ADR 0004 says scanned values can only be `unverified` because OCR is deferred.

## 2. OpenRouter: how PDFs and structured outputs work

Source: [OpenRouter PDF docs](https://openrouter.ai/docs/guides/overview/multimodal/pdfs), [OpenRouter structured outputs docs](https://openrouter.ai/docs/guides/features/structured-outputs).

**PDF input.** On Chat Completions a PDF goes in a `file` content part (base64 data URL or public URL). On the Responses API it is an `input_file` item. The docs say this "works on any model": if the model reads files natively, the PDF is passed straight through; otherwise OpenRouter parses it first. You choose the parser with the `file-parser` plugin:

| `engine` | What it does | Cost (per OpenRouter docs) |
|---|---|---|
| `native` | Passes the PDF to a model that supports file input | Charged as normal input tokens |
| `mistral-ocr` | OCR via Mistral; "best for scanned documents" | $2 per 1,000 pages ($2.2 for US data region); billed even with your own key (BYOK) |
| `cloudflare-ai` | Converts the PDF to Markdown via Cloudflare Workers AI | Free |
| `pdf-text` | Deprecated, redirected to `cloudflare-ai` | Free |

If no engine is set, OpenRouter uses native handling when the model has it, and **falls back to `mistral-ocr`** (paid) when it does not. With `mistral-ocr`, at most 8 page images are forwarded to the model. For Fieldwise that matters: for a model without native PDF input, the model would see parsed text instead of the pages. That is a hidden two-step pipeline, and page numbers become less certain. **For image-only models we should render the pages to images ourselves and send `image_url` parts**, one per page, in order.

**Structured outputs.** Send `response_format: {type: "json_schema", json_schema: {..., strict: true}}` (Chat Completions) or `text.format` (Responses API). Support is **per provider endpoint, not per model**: one model may be served by many providers, and only some enforce the schema. The docs say to set `require_parameters: true` in provider preferences so requests only go to endpoints that support it. They also warn that some providers "treat it as a strong hint, so exact compliance is not guaranteed". Fieldwise's output filter (ADR 0006) and type check already guard against that.

**Quantization.** The [endpoints API](https://openrouter.ai/api/v1/models/qwen/qwen3.6-35b-a3b/endpoints) shows that most providers serving open-weight models run them at reduced precision (fp8, some fp4). That can hurt exact character-for-character copying. OpenRouter's provider preferences can restrict which quantizations are allowed.

Data from [`/api/v1/models`](https://openrouter.ai/api/v1/models): 475 models listed; 321 accept image or file input and list `structured_outputs` or `response_format`. Only a few accept `file` (native PDF): mainly the Google Gemini, OpenAI GPT, Anthropic Claude, xAI Grok and some Mistral and Meta models. **None of the dedicated OCR models below is on OpenRouter.** Searching names and descriptions for "OCR" found only Moondream and Qwen3-VL.

## 3. General VLMs: drop-in candidates

### 3a. Open-weight VLMs (can run on OpenRouter or locally)

Prices are OpenRouter's listed price per 1M input / output tokens (the lowest-priced endpoint is shown; others cost more). Page images count as input tokens. "SO" means OpenRouter lists `structured_outputs` for the model.

| Model (maker) | Size (HF safetensors) | License (model card) | Input | OpenRouter slug · $/1M in/out · SO | Ollama tag · download | Document benchmark |
|---|---|---|---|---|---|---|
| Qwen3.8-27B (Alibaba Qwen) | 27.8B dense | Apache-2.0 | text, image, video | `qwen/qwen3.8-27b` · $0.06 / $1.96 · yes (20 SO endpoints) | `qwen3.8:27b` · 18 GB | OmniDocBench 1.5: 91.1 (vendor-reported) |
| Qwen3.6-35B-A3B (Qwen) | 36B total, 3B active (MoE) | Apache-2.0 | text, image, video | `qwen/qwen3.6-35b-a3b` · $0.10 / $0.89 · yes | `qwen3.6:35b` · 23 GB | OmniDocBench 1.5: 89.9 (vendor-reported) |
| Qwen3.6-27B (Qwen) | 27.8B dense | Apache-2.0 | text, image, video | `qwen/qwen3.6-27b` · $0.32 / $3.20 · yes | `qwen3.6:27b` · 17-18 GB | OmniDocBench 1.5: 89.4 (reported by Qwen on the Qwen3.8 card); OCRBench 89.4 (vendor) |
| Qwen3-VL-235B-A22B-Instruct (Qwen) | 235B MoE | Apache-2.0 | text, image | `qwen/qwen3-vl-235b-a22b-instruct` · $0.21 / $1.90 · yes | `qwen3-vl:235b` · 143 GB | OmniDocBench v1.6_full: 89.78 (official leaderboard) |
| Gemma 4 31B-it (Google DeepMind) | 31.3B dense | Apache-2.0 | text, image, video | `google/gemma-4-31b-it` · $0.20 / $0.40 · yes (`:free` variant: `response_format` only) | `gemma4:31b` · 19 GB | OmniDocBench 1.5 edit distance 0.131, lower is better (vendor-reported); 80.1 overall per Qwen's card |
| Gemma 4 26B-A4B-it (Google DeepMind) | 25.8B total, 4B active (MoE) | Apache-2.0 | text, image, video | `google/gemma-4-26b-a4b-it` · $0.068 / $0.225 · yes | `gemma4:26b` · 16 GB | OmniDocBench 1.5 edit distance 0.149 (vendor); 74.4 overall per Qwen's card |
| Mistral Small 4 (2603) (Mistral AI) | 119B | Apache-2.0 | text, image | `mistralai/mistral-small-2603` · $0.15 / $0.60 · yes (Mistral only) | not checked | none found on card |
| Ministral 3 14B (2512) (Mistral AI) | 13.9B | Apache-2.0 | text, image | `mistralai/ministral-14b-2512` · $0.20 / $0.20 · yes | `ministral-3:14b` · 9.1 GB | none found on card |
| GLM-4.6V (Z.ai) | 108B | MIT | text, image | `z-ai/glm-4.6v` · $0.30 / $0.90 · **no SO endpoint** | not checked | none checked |

Sources: [OpenRouter models API](https://openrouter.ai/api/v1/models); HF cards: [Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B), [Qwen3.6-35B-A3B](https://huggingface.co/Qwen/Qwen3.6-35B-A3B), [Qwen3.6-27B](https://huggingface.co/Qwen/Qwen3.6-27B), [Qwen3-VL-235B](https://huggingface.co/Qwen/Qwen3-VL-235B-A22B-Instruct), [Gemma 4 31B](https://huggingface.co/google/gemma-4-31B-it), [Gemma 4 26B-A4B](https://huggingface.co/google/gemma-4-26B-A4B-it), [Mistral Small 4](https://huggingface.co/mistralai/Mistral-Small-4-119B-2603), [Ministral 3 14B](https://huggingface.co/mistralai/Ministral-3-14B-Instruct-2512), [GLM-4.6V](https://huggingface.co/zai-org/GLM-4.6V); Ollama: [qwen3.8](https://ollama.com/library/qwen3.8/tags), [qwen3.6](https://ollama.com/library/qwen3.6/tags), [qwen3-vl](https://ollama.com/library/qwen3-vl/tags), [gemma4](https://ollama.com/library/gemma4/tags), [ministral-3](https://ollama.com/library/ministral-3); [OmniDocBench](https://github.com/opendatalab/OmniDocBench).

Notes:
- **Multilingual.** The Gemma 4 card says "35+ languages, pre-trained on 140+". The Ministral 3 and Mistral Small 4 cards list German explicitly. The Qwen cards do not list languages in their metadata, so German support for Qwen is unconfirmed from the card.
- **Memory.** Ollama's default tags are about 4-bit. As a rule of thumb (an estimate, not a vendor figure), you need roughly the download size in RAM or VRAM plus several GB for the context, and page images use many tokens. A 27B-35B model therefore needs about 24-32 GB of free (unified) memory. A MoE model (35B-A3B, 26B-A4B) is much faster than a dense 27B/31B model of similar size. With vLLM at BF16 the weights alone take about 2 bytes per parameter (e.g. about 56 GB for 27B).
- **Local structured outputs.** Ollama accepts a JSON schema in the `format` field ([Ollama docs](https://docs.ollama.com/capabilities/structured-outputs)); the docs note that Ollama's cloud does not support structured outputs. vLLM supports `json_schema` structured outputs ([vLLM docs](https://docs.vllm.ai/en/latest/features/structured_outputs.html)). Both constrain decoding locally, so the schema is enforced, not just hinted.
- **How to read the benchmarks.** OmniDocBench scores whole-page Markdown conversion (text, tables, formulas). It does not measure field extraction, verbatim quoting or JSON-schema compliance. "OmniDocBench 1.5" and "v1.6_full" are different versions, and their numbers can't be compared directly.

### 3b. Closed models on OpenRouter with native PDF input (closest drop-in for today's design)

These accept a `file` part, so the current "send the PDF natively" design (ADR 0004) carries over almost unchanged.

| Model | OpenRouter slug | $/1M in / out | SO | Document benchmark |
|---|---|---|---|---|
| Gemini 3 Flash (preview) | `google/gemini-3-flash-preview` | $0.50 / $3.00 | yes (all 6 Google endpoints) | OmniDocBench v1.6_full 92.62 (official leaderboard) |
| Gemini 3.1 Flash-Lite | `google/gemini-3.1-flash-lite` | $0.25 / $1.50 | yes | none found |
| GPT-5.4 mini | `openai/gpt-5.4-mini` | $0.75 / $4.50 | yes | none found (GPT-5.2: 86.59 on v1.6_full, official) |
| Mistral Medium 3.5 | `mistralai/mistral-medium-3-5` | $1.50 / $7.50 | yes | none found |
| Claude Haiku 5.5 / Sonnet 5.5 (for comparison) | `anthropic/claude-haiku-5.5` / `anthropic/claude-sonnet-5.5` | $0.10 / $0.50 · $2.00 / $10.00 | yes | Claude Sonnet 4.5: 85.8 on OmniDocBench 1.5 (as reported by Qwen) |

Sources: [OpenRouter models API](https://openrouter.ai/api/v1/models), [Gemini 3 Flash endpoints](https://openrouter.ai/api/v1/models/google/gemini-3-flash-preview/endpoints), [OmniDocBench README](https://github.com/opendatalab/OmniDocBench), [Qwen3.6-35B-A3B card](https://huggingface.co/Qwen/Qwen3.6-35B-A3B).

**Correction (review, same day): the table above lists older models.** They were picked because they have published benchmark scores. The same [models API](https://openrouter.ai/api/v1/models) lists newer models with native PDF (`file`) input and `structured_outputs` at the model level. None of them has a published document benchmark found here:

| Model | OpenRouter slug | $/1M in / out | Listed |
|---|---|---|---|
| Gemini 3.5 Flash-Lite | `google/gemini-3.5-flash-lite` | $0.30 / $2.50 | 2026-07 |
| Gemini 3.8 Flash | `google/gemini-3.8-flash` | $0.825 / $4.125 | 2026-09 |
| Gemini 4 family (argon, carbon, hydrogen, neon) | `google/gemini-4-*` | $1.50-3.00 / $7.50-15.00 | 2026-10 to 2026-11 |
| GPT-6 Luna | `openai/gpt-6-luna` | $0.10 / $0.50 | 2026-09 |
| GPT-6.1 Terra | `openai/gpt-6.1-terra` | $1.00 / $5.00 | 2026-10 |
| Meta Muse Ember | `meta/muse-ember` | $0.10 / $0.50 | 2026-11 |

Per-endpoint structured-output enforcement for these was not checked (use `require_parameters: true`). Because none has a document benchmark, the choice between them should come from our own eval (ticket 10).

## 4. Dedicated OCR / document-parsing models (two-step pipeline only)

These output page Markdown/HTML (some also give layout boxes). **None is on OpenRouter.** They would be used as OCR → text → an LLM picks the fields, or as a text layer for scanned pages. All are open-weight and served with vLLM according to their cards.

| Model (maker) | Size | License (model card) | Ollama | Benchmark (version, who reported) | Notes |
|---|---|---|---|---|---|
| PaddleOCR-VL-1.6 (Baidu PaddlePaddle) | 0.96B | Apache-2.0 | no library page (official GGUF on HF) | OmniDocBench v1.6_full 96.34 (official leaderboard) | multilingual; vLLM |
| MinerU2.5-Pro-2605 (OpenDataLab / Shanghai AI Lab) | 1.2B | Apache-2.0 | no library page | v1.6_full 95.75 (official) | card lists zh, en |
| GLM-OCR (Z.ai) | 0.9B (card); 1.3B in safetensors | MIT (its pipeline also uses PP-DocLayoutV3, Apache-2.0) | `glm-ocr` · 1.8-2.7 GB | v1.6_full 95.22 (official); 94.62 on v1.5 (vendor) | card lists de; has an "information extraction" mode with a JSON-format prompt (prompt only, no page or quote) |
| dots.ocr (rednote hi lab) | 3.0B | MIT | no library page | v1.6_full 90.77 (official); olmOCR-Bench 79.1 (Datalab's table) | multilingual |
| DeepSeek-OCR 2 (DeepSeek) | 3.4B | Apache-2.0 | `deepseek-ocr` (v1, 6.7 GB); v2 not in library | v1.6_full 90.25 (official) | multilingual |
| olmOCR-2-7B-1025 (Ai2) | 8.3B | Apache-2.0 (card: "intended for research and educational use" under Ai2 guidelines) | no library page | olmOCR-Bench 82.3 ± 1.1 with pipeline v0.4.0 (vendor); v1.6_full 85.74 for "olmOCR" (official) | card language: en |
| Chandra OCR 2 (Datalab) | 5.3B | **modified OpenRAIL-M**: free for research, personal use and startups under $2M funding/revenue; "cannot be used competitively with our API" | no library page | olmOCR-Bench 85.8 ± 0.8 (vendor-reported); 43-language benchmark 77.8% (vendor) | 90+ languages; outputs Markdown/HTML/JSON |
| LightOnOCR-3 (LightOn) | 0.8B / 1B / 4.5B | Apache-2.0 | no library page | none on card (unconfirmed) | released Oct 2026; built on the Qwen3.5 VL architecture (0.8B, 4B) |
| Nanonets-OCR2-3B (Nanonets) | 3.8B | **not stated on card**; fine-tuned from Qwen2.5-VL-3B, which is under the Qwen Research License (unconfirmed for this model) | no library page | v1.6_full 83.61 for the older Nanonets-OCR-s (official) | card lists German among trained languages |

Sources: HF cards: [PaddleOCR-VL-1.6](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6), [MinerU2.5-Pro-2605](https://huggingface.co/opendatalab/MinerU2.5-Pro-2605-1.2B), [GLM-OCR](https://huggingface.co/zai-org/GLM-OCR), [dots.ocr](https://huggingface.co/dots-studio/dots.ocr), [DeepSeek-OCR-2](https://huggingface.co/deepseek-ai/DeepSeek-OCR-2), [olmOCR-2-7B-1025](https://huggingface.co/allenai/olmOCR-2-7B-1025), [chandra-ocr-2](https://huggingface.co/datalab-to/chandra-ocr-2), [LightOnOCR-3-4B](https://huggingface.co/lightonai/LightOnOCR-3-4B), [Nanonets-OCR2-3B](https://huggingface.co/nanonets/Nanonets-OCR2-3B), [Qwen2.5-VL-3B](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct); [OmniDocBench leaderboard](https://github.com/opendatalab/OmniDocBench); Ollama: [glm-ocr](https://ollama.com/library/glm-ocr), [deepseek-ocr](https://ollama.com/library/deepseek-ocr), [Ollama search "ocr"](https://ollama.com/search?q=ocr).

About the leaderboard: the OmniDocBench README table is captioned "v1.6_full", while its news log says the benchmark moved to v1.7 on 2026-04-30. The top entries on 2026-11-29 were small OCR models (Sangfor-OCR 97.12, Youtu-Parsing 97.11, OXR-1.0 97.03), all scoring above the best general VLM listed (Gemini 3 Pro 92.91). The scores combine text, table and formula accuracy, and invoices barely use formulas. The "Text Edit" column (lower is better) is the most relevant: PaddleOCR-VL-1.6 0.033, GLM-OCR 0.044, Gemini 3 Flash 0.066, Qwen3-VL-235B 0.063.

## 5. Recommendation for Fieldwise

Try these first, using the existing eval set (ADR 0011) and comparing the share of fields that end up `verified`:

1. **Hosted, closest drop-in: a native-PDF model via OpenRouter.** These keep ADR 0004's design unchanged (set `engine: "native"`). Gemini 3 Flash (`google/gemini-3-flash-preview`, $0.50 / $3.00) is the only one with an official OmniDocBench score (92.62), and all its endpoints enforce strict structured outputs, but it is an older preview. Newer non-preview options (e.g. `google/gemini-3.5-flash-lite`, `openai/gpt-6-luna`, see the correction in 3b) have no published document scores. Run the eval on two or three of them and pick by measured accuracy and confident-wrong count. These are closed-weight, so they only add a second provider.
2. **Open-weight, hosted now and local later: Qwen3.8-27B** (`qwen/qwen3.8-27b`, Apache-2.0, `ollama pull qwen3.8:27b`, 18 GB). It has the best vendor-reported document score among the open VLMs checked (OmniDocBench 1.5: 91.1), and the same weights run on OpenRouter and on a 32 GB+ machine. It reads images only, so the client has to render pages and send them in order. If local speed is a problem, Qwen3.6-35B-A3B (a MoE model, 23 GB) or Gemma 4 26B-A4B (16 GB) are faster fallbacks.
3. **Optional, for scanned pages: GLM-OCR** (MIT, 0.9B, `ollama pull glm-ocr`, about 2 GB; official v1.6_full 95.22, card lists German). Use it only to produce a text layer for pages that have none, so the source check can run on scans. It does not replace the extraction model.

**Main risks**

- **Benchmarks don't match our task.** No benchmark found measures verbatim quoting, page attribution or schema compliance. Our own source check is the real test.
- **Fidelity on OpenRouter.** Open models are mostly served at fp8/fp4, and structured-output enforcement varies by provider. Pin providers and quantization, and set `require_parameters: true`.
- **Hidden OCR.** If a PDF is sent to a model without native file input and no engine is set, OpenRouter silently applies `mistral-ocr` ($2 per 1,000 pages) and the model never sees the pages.
- **Page numbers with images.** With rendered page images, the model must report the page index correctly. Label each image with its page number in the prompt.
- **Licenses.** Chandra (revenue cap, no competing use) and Nanonets (license not stated) are not safe defaults. olmOCR 2 says it is intended for research and education.
- **Privacy.** OpenRouter routes requests to third-party providers with different data policies. Running locally avoids this.
- **Preview status.** Gemini 3 Flash is labelled "preview" on OpenRouter and may change or be withdrawn. Prefer a non-preview model once the eval has compared them.

## Sources

- OpenRouter models API (no key): https://openrouter.ai/api/v1/models; per-model endpoints: `https://openrouter.ai/api/v1/models/<slug>/endpoints` (e.g. [qwen3.6-35b-a3b](https://openrouter.ai/api/v1/models/qwen/qwen3.6-35b-a3b/endpoints), [gemini-3-flash-preview](https://openrouter.ai/api/v1/models/google/gemini-3-flash-preview/endpoints))
- OpenRouter PDF inputs: https://openrouter.ai/docs/guides/overview/multimodal/pdfs
- OpenRouter structured outputs: https://openrouter.ai/docs/guides/features/structured-outputs
- OmniDocBench repo and leaderboard: https://github.com/opendatalab/OmniDocBench
- olmOCR-Bench dataset: https://huggingface.co/datasets/allenai/olmOCR-bench (scores taken from the olmOCR-2 and Chandra 2 model cards)
- Hugging Face model cards and Hub API (`https://huggingface.co/api/models/<id>`) for every model linked in sections 3 and 4
- Ollama library: https://ollama.com/library (pages linked above); Ollama structured outputs: https://docs.ollama.com/capabilities/structured-outputs
- vLLM structured outputs: https://docs.vllm.ai/en/latest/features/structured_outputs.html
