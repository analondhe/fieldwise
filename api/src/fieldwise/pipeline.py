"""Per-document extraction: call the model client, keep only defined fields, persist.

Ticket 03 adds checks and statuses; ticket 04 adds the single retry.
"""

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
        values = schema.parse(raw.output)  # output filter: undefined keys are dropped here
        self.db.save_extraction(
            document_id,
            values,
            model=raw.model,
            input_tokens=raw.usage.input_tokens,
            output_tokens=raw.usage.output_tokens,
        )
