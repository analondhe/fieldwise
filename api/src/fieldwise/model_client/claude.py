"""Claude implementation of the model client.

The PDF is sent natively (Claude sees text and page images, ADR 0004). The answer is
constrained with structured outputs (`output_config.format`) built from the runtime
schema; forced tool choice is not available on current Claude models.
"""

import base64
import json
from collections.abc import Mapping

import anthropic

from fieldwise.fields import RuntimeSchema
from fieldwise.model_client.base import (
    DocumentInput,
    ModelClientError,
    RawExtraction,
    Usage,
)
from fieldwise.model_client.prompt import SYSTEM_PROMPT, request_text
from fieldwise.pricing import claude_cost

MAX_TOKENS = 16000
# Server-side refusal fallback is available for these model families (not Haiku).
_FALLBACK_PREFIXES = ("claude-sonnet-5-5", "claude-opus-5", "claude-fable-5")
_FALLBACK_BETA = "server-side-fallback-2026-07-01"
_NO_CREDENTIALS = "No valid Anthropic credentials: set ANTHROPIC_API_KEY in .env and restart."


class ClaudeModelClient:
    def __init__(self, model: str, client: anthropic.Anthropic | None = None):
        self.model = model
        self._client = client or anthropic.Anthropic()

    def extract(
        self,
        document: DocumentInput,
        schema: RuntimeSchema,
        hints: Mapping[str, str] | None = None,
    ) -> RawExtraction:
        extra: dict = {}
        if self.model.startswith(_FALLBACK_PREFIXES):
            extra = {"betas": [_FALLBACK_BETA], "fallbacks": "default"}
        try:
            response = self._client.beta.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=SYSTEM_PROMPT,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "document",
                                "source": {
                                    "type": "base64",
                                    "media_type": "application/pdf",
                                    "data": base64.standard_b64encode(document.pdf_bytes).decode(),
                                },
                            },
                            {
                                "type": "text",
                                "text": request_text(schema, hints),
                            },
                        ],
                    }
                ],
                output_config={"format": {"type": "json_schema", "schema": schema.json_schema()}},
                **extra,
            )
        except TypeError as exc:
            # The SDK raises TypeError when no credentials can be resolved.
            if "authentication" not in str(exc).lower():
                raise
            raise ModelClientError(_NO_CREDENTIALS) from exc
        except anthropic.AuthenticationError as exc:
            raise ModelClientError(f"{_NO_CREDENTIALS} ({exc.message})") from exc
        except anthropic.APIConnectionError as exc:
            raise ModelClientError(f"Could not reach the model API: {exc}") from exc
        except anthropic.APIStatusError as exc:
            raise ModelClientError(f"Model API error ({exc.status_code}): {exc.message}") from exc

        if response.stop_reason == "refusal":
            raise ModelClientError("The model declined to process this document.")
        if response.stop_reason == "max_tokens":
            raise ModelClientError("The model's answer was cut off (max_tokens).")
        text = next((b.text for b in response.content if b.type == "text"), None)
        if text is None:
            raise ModelClientError("The model returned no structured output.")
        try:
            output = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ModelClientError("The model returned malformed JSON.") from exc

        return RawExtraction(
            output=output,
            usage=Usage(
                response.usage.input_tokens,
                response.usage.output_tokens,
                claude_cost(
                    response.model, response.usage.input_tokens, response.usage.output_tokens
                ),
            ),
            model=response.model,
        )
