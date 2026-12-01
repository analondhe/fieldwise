import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from fieldwise.config import ModelProvider, Settings
from fieldwise.db import Database
from fieldwise.errors import install_error_handlers
from fieldwise.model_client import ModelClient
from fieldwise.pipeline import ExtractionPipeline
from fieldwise.routes import router
from fieldwise.storage import Storage
from fieldwise.tracing import Tracer
from fieldwise.worker import Worker


def build_model_client(settings: Settings) -> ModelClient:
    """The real model client for the configured provider (ADR 0003, 0018)."""
    if settings.demo:
        from fieldwise.demo import ReplayModelClient, load_samples

        return ReplayModelClient(load_samples(settings.demo_dir))
    if settings.model_provider is ModelProvider.OPENROUTER:
        from fieldwise.model_client.openrouter import OpenRouterModelClient

        key = settings.openrouter_api_key
        return OpenRouterModelClient(
            model=settings.resolved_model,
            api_key=key.get_secret_value() if key else None,
            max_pages=settings.max_image_pages,
            reasoning_effort=settings.openrouter_reasoning_effort,
        )
    from fieldwise.model_client.claude import ClaudeModelClient

    return ClaudeModelClient(model=settings.resolved_model)


def create_app(
    settings: Settings | None = None, model_client: ModelClient | None = None
) -> FastAPI:
    """Build the API. Tests pass a fake `model_client`; otherwise the configured provider."""
    settings = settings or Settings()
    logging.basicConfig(level=logging.INFO)

    if model_client is None:
        model_client = build_model_client(settings)

    db = Database(settings.database_path)
    storage = Storage(settings.uploads_dir, settings.exports_dir)
    tracer = Tracer(settings.mlflow_tracking_uri, settings.mlflow_experiment)
    worker = Worker(db, ExtractionPipeline(db, storage, model_client, tracer))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        db.init()
        storage.init()
        worker.start()
        try:
            yield
        finally:
            worker.stop()
            tracer.flush()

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
    app.state.tracer = tracer
    app.state.samples = {}
    if settings.demo:
        from fieldwise.demo import load_samples

        app.state.samples = load_samples(settings.demo_dir)
    install_error_handlers(app)
    app.include_router(router)
    return app
