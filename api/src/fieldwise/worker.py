"""The single background worker thread (ADR 0014).

Runs are queued by ID; documents are processed strictly one at a time across all runs.
"""

import logging
import queue
import threading

from fieldwise.db import Database
from fieldwise.fields import build_runtime_schema
from fieldwise.model_client import ModelClientError
from fieldwise.pipeline import ExtractionPipeline

log = logging.getLogger(__name__)

_STOP = object()
INTERRUPTED = "Processing was interrupted by an API restart."


class Worker:
    def __init__(self, db: Database, pipeline: ExtractionPipeline):
        self.db = db
        self.pipeline = pipeline
        self._queue: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._recover()
        self._thread = threading.Thread(target=self._loop, name="fieldwise-worker", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 10) -> None:
        self._queue.put(_STOP)
        if self._thread:
            self._thread.join(timeout)

    def enqueue(self, run_id: str) -> None:
        self._queue.put(run_id)

    def _recover(self) -> None:
        """After a restart: fail documents cut off mid-processing, re-queue unfinished runs."""
        self.db.fail_interrupted_documents(INTERRUPTED)
        for run_id in self.db.run_ids_in_states(("pending", "processing")):
            self.enqueue(run_id)

    def _loop(self) -> None:
        while True:
            item = self._queue.get()
            if item is _STOP:
                return
            try:
                self.process_run(item)
            except Exception:
                log.exception("Run %s could not be processed", item)

    def process_run(self, run_id: str) -> None:
        run = self.db.get_run(run_id)
        if run is None or run["state"] not in ("pending", "processing"):
            return
        self.db.set_run_state(run_id, "processing")
        schema = build_runtime_schema(self.db.get_field_definitions(run_id))
        for doc in self.db.get_documents(run_id):
            if doc["state"] != "pending":
                continue
            self.db.set_document_state(doc["id"], "processing")
            try:
                self.pipeline.process_document(
                    run_id, doc["id"], doc["filename"], doc["stored_path"], schema
                )
            except ModelClientError as exc:
                self.db.set_document_state(doc["id"], "failed", str(exc))
            except Exception as exc:
                log.exception("Document %s failed", doc["id"])
                self.db.set_document_state(
                    doc["id"], "failed", f"Internal error: {type(exc).__name__}"
                )
        self.db.set_run_state(run_id, "ready_for_review")
