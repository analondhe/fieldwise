"""Per-document extraction: call the model client, keep only defined fields, check, persist.

Ticket 03 adds the source check; ticket 04 adds the single retry.
"""

from fieldwise.checks import type_check
from fieldwise.db import Database
from fieldwise.fields import RuntimeSchema
from fieldwise.model_client import DocumentInput, ModelClient
from fieldwise.storage import Storage


class ExtractionPipeline:
    def __init__(self, db: Database, storage: Storage, model_client: ModelClient):
        self.db = db
        self.storage = storage
        self.model_client = model_client

    def process_document(
        self, document_id: str, filename: str, stored_path: str, schema: RuntimeSchema
    ) -> None:
        document = DocumentInput(filename=filename, pdf_bytes=self.storage.read_pdf(stored_path))
        raw = self.model_client.extract(document, schema)
        outputs = schema.parse(raw.output)  # output filter: undefined keys are dropped here
        checked = {
            f.name: (outputs[f.name], type_check(f, outputs[f.name].value)) for f in schema.fields
        }
        self.db.save_extraction(
            document_id,
            checked,
            model=raw.model,
            input_tokens=raw.usage.input_tokens,
            output_tokens=raw.usage.output_tokens,
        )
