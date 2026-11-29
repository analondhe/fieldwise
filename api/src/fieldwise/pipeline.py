"""Per-document extraction: call the model client, keep only defined fields, check, persist.

Ticket 04 adds the single retry.
"""

from fieldwise.checks import TextLayer, check_value
from fieldwise.db import Database
from fieldwise.fields import RuntimeSchema
from fieldwise.model_client import DocumentInput, ModelClient
from fieldwise.pdf import text_layer
from fieldwise.storage import Storage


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
        raw = self.model_client.extract(document, schema)
        outputs = schema.parse(raw.output)  # output filter: undefined keys are dropped here
        layer = TextLayer(text_layer(pdf_bytes))  # local text, used only for the source check
        checked = {
            f.name: (
                outputs[f.name],
                check_value(
                    f,
                    outputs[f.name].value,
                    outputs[f.name].page,
                    outputs[f.name].source_text,
                    layer,
                ),
            )
            for f in schema.fields
        }
        self.db.save_extraction(
            document_id,
            checked,
            model=raw.model,
            input_tokens=raw.usage.input_tokens,
            output_tokens=raw.usage.output_tokens,
        )
