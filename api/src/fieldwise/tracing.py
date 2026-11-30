"""MLflow tracing of document extraction (ADR 0012, 0023).

Tracing is on when a tracking URI is set and off otherwise (tests, demo, a bare `uv run`).
It must never break or stall extraction: if MLflow can't be reached, the document is
processed untraced, a warning is logged, and setup is tried again a minute later.

Spans carry prompts, model answers, and check results, but never the PDF or page images.
"""

import logging
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fieldwise.model_client import RawExtraction

log = logging.getLogger(__name__)

RETRY_SETUP_AFTER_S = 60.0
# MLflow retries HTTP calls for minutes by default; setup runs on the worker thread, so keep
# it short. Span export itself happens on MLflow's own background thread.
_MLFLOW_HTTP_ENV = {"MLFLOW_HTTP_REQUEST_MAX_RETRIES": "1", "MLFLOW_HTTP_REQUEST_TIMEOUT": "5"}


class _NoSpan:
    """Stands in for a span when tracing is off."""

    def set_inputs(self, inputs: Any) -> None: ...

    def set_outputs(self, outputs: Any) -> None: ...

    def set_attribute(self, key: str, value: Any) -> None: ...


NO_SPAN = _NoSpan()


class Tracer:
    """Opens spans for one document at a time (the single worker thread, ADR 0014)."""

    def __init__(self, tracking_uri: str | None = None, experiment: str = "fieldwise"):
        self.tracking_uri = tracking_uri
        self.experiment = experiment
        self._mlflow: Any = None  # the module, once set up
        self._next_setup = 0.0
        self._active = False  # inside a traced document

    @property
    def enabled(self) -> bool:
        return self.tracking_uri is not None

    def _setup(self) -> bool:
        if self._mlflow is not None:
            return True
        if not self.enabled or time.monotonic() < self._next_setup:
            return False
        for key, value in _MLFLOW_HTTP_ENV.items():
            os.environ.setdefault(key, value)
        try:
            import mlflow

            mlflow.set_tracking_uri(self.tracking_uri)
            mlflow.set_experiment(self.experiment)
        except Exception as exc:
            log.warning("MLflow tracing unavailable (%s); extracting without traces.", exc)
            self._next_setup = time.monotonic() + RETRY_SETUP_AFTER_S
            return False
        self._mlflow = mlflow
        return True

    @contextmanager
    def document(self, inputs: dict[str, Any], tags: dict[str, str]) -> Iterator[Any]:
        """The root span of one document's extraction: its trace."""
        if not self._setup():
            yield NO_SPAN
            return
        self._active = True
        try:
            with self._mlflow.start_span("extract_document", span_type="CHAIN") as span:
                span.set_inputs(inputs)
                self._mlflow.update_current_trace(tags=tags)
                yield span
        finally:
            self._active = False

    @contextmanager
    def span(self, name: str, span_type: str, inputs: Any = None) -> Iterator[Any]:
        """A child span inside the current document; a no-op outside one."""
        if not self._active:
            yield NO_SPAN
            return
        with self._mlflow.start_span(name, span_type=span_type) as span:
            if inputs is not None:
                span.set_inputs(inputs)
            yield span

    def flush(self) -> None:
        """Wait for spans still being exported (on shutdown, and in tests)."""
        if self._mlflow is not None:
            try:
                self._mlflow.flush_trace_async_logging()
            except Exception as exc:
                log.warning("Could not flush MLflow traces: %s", exc)


def record_model_call(span: Any, raw: RawExtraction) -> None:
    """The model's raw answer (before the output filter), tokens, and cost on an LLM span."""
    usage = raw.usage
    span.set_outputs(raw.output)
    span.set_attribute("mlflow.llm.model", raw.model)
    span.set_attribute(
        "mlflow.chat.tokenUsage",
        {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "total_tokens": usage.input_tokens + usage.output_tokens,
        },
    )
    # Always set, even to None: an explicit value stops MLflow estimating its own (ADR 0023).
    span.set_attribute(
        "mlflow.llm.cost", None if usage.cost_usd is None else {"total_cost": usage.cost_usd}
    )
