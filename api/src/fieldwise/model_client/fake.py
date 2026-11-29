"""A scripted model client for tests (ADR 0011). The only substitution in the test suite."""

import threading
from dataclasses import dataclass
from typing import Any

from fieldwise.fields import RuntimeSchema
from fieldwise.model_client.base import DocumentInput, ModelClientError, RawExtraction, Usage


@dataclass(frozen=True)
class FakeCall:
    filename: str
    field_names: list[str]
    json_schema: dict[str, Any]


class FakeModelClient:
    """Returns scripted raw outputs keyed by document filename.

    A script is either the raw output dict (may include keys that were never
    requested) or an exception to raise. `hold()` makes `extract` block until
    `release()`, so tests can observe runs while they are being processed.
    """

    def __init__(self) -> None:
        self._scripts: dict[str, Any] = {}
        self._gate = threading.Event()
        self._gate.set()
        self._lock = threading.Lock()
        self.calls: list[FakeCall] = []

    def script(self, filename: str, output: dict[str, Any] | Exception) -> None:
        self._scripts[filename] = output

    def hold(self) -> None:
        self._gate.clear()

    def release(self) -> None:
        self._gate.set()

    def extract(self, document: DocumentInput, schema: RuntimeSchema) -> RawExtraction:
        with self._lock:
            self.calls.append(FakeCall(document.filename, schema.names, schema.json_schema()))
        if not self._gate.wait(timeout=30):
            raise ModelClientError("Fake model client was held for too long.")
        if document.filename not in self._scripts:
            raise ModelClientError(f"No fake extraction scripted for {document.filename!r}.")
        scripted = self._scripts[document.filename]
        if isinstance(scripted, Exception):
            raise scripted
        return RawExtraction(output=scripted, usage=Usage(1000, 100), model="fake")
