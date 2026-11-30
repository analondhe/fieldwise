"""Per-document extraction: call the model client, keep only defined fields, check, retry
once with reasons (ADR 0019), persist."""

import logging

from fieldwise.checks import CheckResult, Status, TextLayer, check_value
from fieldwise.db import Database
from fieldwise.fields import (
    FieldDefinition,
    FieldOutput,
    FieldType,
    RuntimeSchema,
    build_runtime_schema,
)
from fieldwise.model_client import DocumentInput, ModelClient, ModelClientError
from fieldwise.pdf import text_layer
from fieldwise.storage import Storage
from fieldwise.tables import RANK, check_table, verified_cells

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
    def __init__(self, db: Database, storage: Storage, model_client: ModelClient):
        self.db = db
        self.storage = storage
        self.model_client = model_client

    def process_document(
        self, document_id: str, filename: str, stored_path: str, schema: RuntimeSchema
    ) -> None:
        pdf_bytes = self.storage.read_pdf(stored_path)
        document = DocumentInput(filename=filename, pdf_bytes=pdf_bytes)
        layer = TextLayer(text_layer(pdf_bytes))  # local text, used only for the source check

        raw = self.model_client.extract(document, schema)
        checked = _check_all(schema, raw.output, layer)
        input_tokens, output_tokens = raw.usage.input_tokens, raw.usage.output_tokens

        retried: set[str] = set()
        failing = [f for f in schema.fields if checked[f.name][1].status is not Status.VERIFIED]
        if failing:
            retry_schema = build_runtime_schema(failing)
            hints = {f.name: _retry_hint(f, *checked[f.name]) for f in failing}
            try:
                retry = self.model_client.extract(document, retry_schema, hints)
            except ModelClientError as exc:
                log.warning("Retry failed for document %s: %s", document_id, exc)
            else:
                input_tokens += retry.usage.input_tokens
                output_tokens += retry.usage.output_tokens
                retried = {f.name for f in failing}
                for name, candidate in _check_all(retry_schema, retry.output, layer).items():
                    if _score(retry_schema, name, candidate[1]) > _score(
                        retry_schema, name, checked[name][1]
                    ):
                        checked[name] = candidate

        self.db.save_extraction(
            document_id,
            checked,
            retried=retried,
            model=raw.model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )


def _check_all(schema: RuntimeSchema, raw_output: object, layer: TextLayer) -> Checked:
    outputs = schema.parse(raw_output)  # output filter: undefined keys are dropped here
    return {f.name: (outputs[f.name], _check(f, outputs[f.name], layer)) for f in schema.fields}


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
