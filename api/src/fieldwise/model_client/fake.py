"""A scripted model client for tests (ADR 0011). The only substitution in the test suite."""

import threading
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from fieldwise.fields import RuntimeSchema
from fieldwise.model_client.base import DocumentInput, ModelClientError, RawExtraction, Usage


@dataclass(frozen=True)
class FakeCall:
    filename: str
    field_names: list[str]
    json_schema: dict[str, Any]
    hints: dict[str, str] | None


class FakeModelClient:
    """Returns scripted raw outputs keyed by document filename.

    A script is one or more responses, used for successive calls on that document
    (the last one repeats). Each response is the raw output dict (may include keys
    that were never requested) or an exception to raise. `hold()` makes `extract`
    block until `release()`, so tests can observe runs while they are being processed.
    """

    def __init__(self) -> None:
        self._scripts: dict[str, list[Any]] = {}
        self._gate = threading.Event()
        self._gate.set()
        self._lock = threading.Lock()
        self.calls: list[FakeCall] = []
        self.cost_usd: float | None = 0.003  # per call; None plays a model with no known price

    def script(self, filename: str, *responses: dict[str, Any] | Exception) -> None:
        self._scripts[filename] = list(responses)

    def hold(self) -> None:
        self._gate.clear()

    def release(self) -> None:
        self._gate.set()

    def extract(
        self,
        document: DocumentInput,
        schema: RuntimeSchema,
        hints: Mapping[str, str] | None = None,
    ) -> RawExtraction:
        with self._lock:
            attempt = sum(1 for c in self.calls if c.filename == document.filename)
            self.calls.append(
                FakeCall(
                    document.filename,
                    schema.names,
                    schema.json_schema(),
                    dict(hints) if hints is not None else None,
                )
            )
        if not self._gate.wait(timeout=30):
            raise ModelClientError("Fake model client was held for too long.")
        if document.filename not in self._scripts:
            raise ModelClientError(f"No fake extraction scripted for {document.filename!r}.")
        responses = self._scripts[document.filename]
        scripted = responses[min(attempt, len(responses) - 1)]
        if isinstance(scripted, Exception):
            raise scripted
        return RawExtraction(output=scripted, usage=Usage(1000, 100, self.cost_usd), model="fake")
