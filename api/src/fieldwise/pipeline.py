"""Per-document extraction: call the model client, keep only defined fields, check, retry
once with reasons (ADR 0019), persist. Each document is traced in MLflow when enabled
(ADR 0012, 0023)."""

import logging
from typing import Any

from fieldwise.checks import CheckResult, Status, TextLayer, check_value
from fieldwise.db import Database
from fieldwise.fields import (
    FieldDefinition,
    FieldOutput,
    FieldType,
    RuntimeSchema,
    build_runtime_schema,
)
from fieldwise.model_client import (
    DocumentInput,
    ModelClient,
    ModelClientError,
    RawExtraction,
    Usage,
)
from fieldwise.model_client.prompt import request_text
from fieldwise.pdf import text_layer
from fieldwise.storage import Storage
from fieldwise.tables import RANK, check_table, verified_cells
from fieldwise.tracing import Tracer, record_model_call

log = logging.getLogger(__name__)

Checked = dict[str, tuple[FieldOutput, CheckResult]]

_RETRY_INSTRUCTION = {
    Status.UNVERIFIED: "Quote a short span copied exactly from one single line of the "
    "document that contains the value. If the label is on another line or in another "
    "column, quote only the value's own line.",
    Status.INVALID: "Copy the value exactly as it is printed in the document.",
    Status.MISSING: "Look again carefully. Return null only if the document truly does not "
    "contain it.",
}
_TABLE_RETRY_INSTRUCTION = (
    "Return every row again. For each row, quote that row's own single line exactly as "
    "source_text, and copy each cell exactly as it is printed on that line: just the "
    "cell's own value, without a unit or label next to it."
)


class ExtractionPipeline:
    def __init__(
        self,
        db: Database,
        storage: Storage,
        model_client: ModelClient,
        tracer: Tracer | None = None,
    ):
        self.db = db
        self.storage = storage
        self.model_client = model_client
        self.tracer = tracer or Tracer()

    def process_document(
        self,
        run_id: str,
        document_id: str,
        filename: str,
        stored_path: str,
        schema: RuntimeSchema,
    ) -> None:
        pdf_bytes = self.storage.read_pdf(stored_path)
        document = DocumentInput(filename=filename, pdf_bytes=pdf_bytes)
        trace_inputs = {
            "run_id": run_id,
            "document_id": document_id,
            "filename": filename,
            "pdf_bytes": len(pdf_bytes),  # the PDF itself is never traced (ADR 0023)
            "fields": schema.names,
        }
        tags = {"run_id": run_id, "document_id": document_id, "filename": filename}
        with self.tracer.document(trace_inputs, tags) as root:
            with self.tracer.span("text_layer", "PARSER") as span:
                layer = TextLayer(text_layer(pdf_bytes))  # local text, only for the source check
                span.set_outputs({"pages": layer.page_count})

            raw = self._call(document, schema, None, "model_call")
            calls = [raw.usage]
            checked = self._check_all("checks", schema, raw.output, layer)

            retried: set[str] = set()
            failing = [f for f in schema.fields if checked[f.name][1].status is not Status.VERIFIED]
            if failing:
                with self.tracer.span(
                    "retry", "CHAIN", {"fields": [f.name for f in failing]}
                ) as span:
                    retry_schema = build_runtime_schema(failing)
                    hints = {f.name: _retry_hint(f, *checked[f.name]) for f in failing}
                    try:
                        retry = self._call(document, retry_schema, hints, "model_call (retry)")
                    except ModelClientError as exc:
                        log.warning("Retry failed for document %s: %s", document_id, exc)
                        span.set_outputs({"error": str(exc), "kept": "first attempt"})
                    else:
                        calls.append(retry.usage)
                        retried = {f.name for f in failing}
                        replaced = []
                        candidates = self._check_all(
                            "checks (retry)", retry_schema, retry.output, layer
                        )
                        for name, candidate in candidates.items():
                            if _score(retry_schema, name, candidate[1]) > _score(
                                retry_schema, name, checked[name][1]
                            ):
                                checked[name] = candidate
                                replaced.append(name)
                        span.set_outputs({"replaced_by_retry": replaced})

            usage = _total(calls)
            statuses = {name: check.status.value for name, (_, check) in checked.items()}
            root.set_outputs({"statuses": statuses, "retried": sorted(retried), **usage})
            self.db.save_extraction(document_id, checked, retried=retried, model=raw.model, **usage)

    def _call(
        self,
        document: DocumentInput,
        schema: RuntimeSchema,
        hints: dict[str, str] | None,
        span_name: str,
    ) -> RawExtraction:
        inputs = {"prompt": request_text(schema, hints), "fields": schema.names}
        with self.tracer.span(span_name, "LLM", inputs) as span:
            raw = self.model_client.extract(document, schema, hints)
            record_model_call(span, raw)
            return raw

    def _check_all(
        self, span_name: str, schema: RuntimeSchema, raw_output: object, layer: TextLayer
    ) -> Checked:
        with self.tracer.span(span_name, "CHAIN") as span:
            outputs = schema.parse(raw_output)  # output filter: undefined keys are dropped here
            checked: Checked = {}
            for f in schema.fields:
                output = outputs[f.name]
                with self.tracer.span(f"check {f.name}", "GUARDRAIL", _output_view(output)) as c:
                    result = _check(f, output, layer)
                    c.set_outputs(
                        {
                            "status": result.status.value,
                            "detail": result.detail,
                            "value": result.value,
                            "page": result.page,
                        }
                    )
                checked[f.name] = (output, result)
            span.set_outputs({name: check.status.value for name, (_, check) in checked.items()})
            return checked


def _output_view(output: FieldOutput) -> dict[str, Any]:
    value = output.value
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    return {"value": value, "page": output.page, "source_text": output.source_text}


def _total(calls: list[Usage]) -> dict[str, Any]:
    """Tokens and cost over all model calls; cost is None if any call's price is unknown."""
    costs = [u.cost_usd for u in calls]
    return {
        "input_tokens": sum(u.input_tokens for u in calls),
        "output_tokens": sum(u.output_tokens for u in calls),
        "cost_usd": None if None in costs else sum(costs),
    }


def _check(field: FieldDefinition, output: FieldOutput, layer: TextLayer) -> CheckResult:
    if field.type is FieldType.TABLE:
        return check_table(field, output.value, layer)
    return check_value(field, output.value, output.page, output.source_text, layer)


def _score(schema: RuntimeSchema, name: str, check: CheckResult) -> tuple[int, int]:
    """A retried value replaces the original only if it scores higher: a better status,
    or for a table the same status with more verified cells (ADR 0019, 0022)."""
    is_table = next(f for f in schema.fields if f.name == name).type is FieldType.TABLE
    return RANK[check.status], verified_cells(check) if is_table else 0


def _retry_hint(field: FieldDefinition, output: FieldOutput, check: CheckResult) -> str:
    """Why the first attempt failed (code-generated), plus what to do instead."""
    if field.type is FieldType.TABLE:
        reason = "No rows were found." if check.value is None else check.detail
        return f"{reason} {_TABLE_RETRY_INSTRUCTION}"
    if check.status is Status.MISSING:
        reason = "No value was found."
    else:
        reason = check.detail or f"The value was {check.status.value}."
        if output.source_text:
            reason += f" (Your value: {output.value!r}; your source text: {output.source_text!r}.)"
        else:
            reason += f" (Your value: {output.value!r}.)"
    return f"{reason} {_RETRY_INSTRUCTION[check.status]}"
