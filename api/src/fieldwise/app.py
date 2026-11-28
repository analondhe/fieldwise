import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from fieldwise.config import Settings
from fieldwise.db import Database
from fieldwise.errors import install_error_handlers
from fieldwise.model_client import ModelClient
from fieldwise.pipeline import ExtractionPipeline
from fieldwise.routes import router
from fieldwise.storage import Storage
from fieldwise.worker import Worker


def create_app(
    settings: Settings | None = None, model_client: ModelClient | None = None
) -> FastAPI:
    """Build the API. Tests pass a fake `model_client`; otherwise Claude is used."""
    settings = settings or Settings()
    logging.basicConfig(level=logging.INFO)

    if model_client is None:
        from fieldwise.model_client.claude import ClaudeModelClient

        model_client = ClaudeModelClient(model=settings.model)

    db = Database(settings.database_path)
    storage = Storage(settings.uploads_dir)
    worker = Worker(db, ExtractionPipeline(db, storage, model_client))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        db.init()
        storage.init()
        worker.start()
        try:
            yield
        finally:
            worker.stop()

    app = FastAPI(
        title="Fieldwise API",
        version="0.1.0",
        description="Extract user-selected fields from PDFs with code-verified statuses.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.db = db
    app.state.storage = storage
    app.state.worker = worker
    install_error_handlers(app)
    app.include_router(router)
    return app
