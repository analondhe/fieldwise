"""OpenRouter implementation of the model client, for open-weight models such as Qwen (ADR 0018).

Pages are rendered locally and sent as images, each labelled with its page number;
OpenRouter's own PDF parsing is not used. The answer is constrained with a strict JSON
schema, routed only to providers that enforce it and don't keep the documents.
"""

import base64
import json
from collections.abc import Mapping
from typing import Any

import httpx

from fieldwise.fields import RuntimeSchema
from fieldwise.model_client.base import DocumentInput, ModelClientError, RawExtraction, Usage
from fieldwise.model_client.prompt import SYSTEM_PROMPT, request_text
from fieldwise.pdf import UnreadablePdf, render_pages

API_URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_TOKENS = 16000
TIMEOUT_SECONDS = 300
_NO_CREDENTIALS = "No valid OpenRouter key: set OPENROUTER_API_KEY in .env and restart."

PROVIDER_PREFERENCES = {
    "require_parameters": True,  # only providers that enforce response_format
    "data_collection": "deny",  # only providers that don't store or train on the documents
}


class OpenRouterModelClient:
    def __init__(
        self,
        model: str,
        api_key: str | None,
        max_pages: int = 30,
        reasoning_effort: str | None = "none",
        http_client: httpx.Client | None = None,
    ):
        self.model = model
        self._api_key = api_key
        self._max_pages = max_pages
        self._reasoning_effort = reasoning_effort or None
        self._http = http_client or httpx.Client(timeout=TIMEOUT_SECONDS)

    def extract(
        self,
        document: DocumentInput,
        schema: RuntimeSchema,
        hints: Mapping[str, str] | None = None,
    ) -> RawExtraction:
        if not self._api_key:
            raise ModelClientError(_NO_CREDENTIALS)
        try:
            pages = render_pages(document.pdf_bytes, max_pages=self._max_pages)
        except UnreadablePdf as exc:
            raise ModelClientError(f"The document can't be sent as page images: {exc}.") from exc

        content: list[dict[str, Any]] = []
        for number, jpeg in enumerate(pages, start=1):
            content.append({"type": "text", "text": f"Page {number}:"})
            content.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
                    },
                }
            )
        content.append(
            {
                "type": "text",
                "text": f"The document has {len(pages)} page(s), shown above in order.\n"
                + request_text(schema, hints),
            }
        )
        body = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "fields", "strict": True, "schema": schema.json_schema()},
            },
            "provider": PROVIDER_PREFERENCES,
        }
        if self._reasoning_effort:
            # Copying values needs no long deliberation; "none" turns thinking off.
            body["reasoning"] = {"effort": self._reasoning_effort}

        try:
            response = self._http.post(
                API_URL, json=body, headers={"Authorization": f"Bearer {self._api_key}"}
            )
        except httpx.HTTPError as exc:
            raise ModelClientError(f"Could not reach OpenRouter: {exc}") from exc
        data = _json(response)
        if response.status_code != 200:
            raise ModelClientError(_error_message(response.status_code, data))

        choices = data.get("choices") or []
        if not choices:
            raise ModelClientError(_error_message(response.status_code, data))
        choice = choices[0]
        if choice.get("finish_reason") == "length":
            raise ModelClientError("The model's answer was cut off (max_tokens).")
        message = choice.get("message") or {}
        if message.get("refusal"):
            raise ModelClientError("The model declined to process this document.")
        try:
            output = json.loads(message.get("content") or "")
        except json.JSONDecodeError as exc:
            raise ModelClientError("The model returned malformed JSON.") from exc

        usage = data.get("usage") or {}
        cost = usage.get("cost")  # what OpenRouter billed for this call, in USD (ADR 0023)
        return RawExtraction(
            output=output,
            usage=Usage(
                usage.get("prompt_tokens", 0),
                usage.get("completion_tokens", 0),
                float(cost) if isinstance(cost, int | float) else None,
            ),
            model=data.get("model") or self.model,
        )


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _error_message(status: int, data: dict[str, Any]) -> str:
    error = data.get("error") if isinstance(data.get("error"), dict) else {}
    detail = error.get("message") or "no details"
    if status == 401:
        return f"{_NO_CREDENTIALS} ({detail})"
    if status == 402:
        return f"OpenRouter account has insufficient credits ({detail})."
    if status == 404:
        return (
            "No OpenRouter provider can serve this request with the required settings "
            f"(structured outputs, no data collection): {detail}"
        )
    if status == 429:
        return f"OpenRouter rate limit reached; try again later ({detail})."
    return f"OpenRouter error ({status}): {detail}"
