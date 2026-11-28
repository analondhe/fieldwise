"""The provider-agnostic model client interface (ADR 0003)."""

from dataclasses import dataclass, field
from typing import Any, Protocol

from fieldwise.fields import RuntimeSchema


@dataclass(frozen=True)
class DocumentInput:
    filename: str
    pdf_bytes: bytes


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True)
class RawExtraction:
    """The model's output, unfiltered and unchecked.

    `output` maps field name -> {"value", "page", "source_text"}, but may contain
    anything; only the runtime schema decides what is kept (ADR 0006).
    """

    output: Any
    usage: Usage = field(default_factory=Usage)
    model: str = ""


class ModelClientError(Exception):
    """The model could not produce an extraction for this document."""


class ModelClient(Protocol):
    def extract(self, document: DocumentInput, schema: RuntimeSchema) -> RawExtraction:
        """Extract the schema's fields from the PDF: value, page, and verbatim source text."""
        ...
