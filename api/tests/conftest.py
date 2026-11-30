import json
import os
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fieldwise.app import create_app
from fieldwise.config import Settings
from fieldwise.model_client.fake import FakeModelClient

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")  # MLflow prints hints for agents

FIXTURES = Path(__file__).parent / "fixtures"
# Sample invoice from the invoice2data project (MIT); fictional company and data.
INVOICE_PDF = FIXTURES / "azure_interior_invoice.pdf"

INVOICE_FIELDS = [
    {"name": "invoice_number", "type": "text", "description": "The invoice number"},
    {"name": "vendor_name", "type": "text", "description": "Company that issued the invoice"},
    {"name": "total", "type": "text", "description": "Grand total including tax"},
]


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def fake() -> FakeModelClient:
    return FakeModelClient()


@pytest.fixture
def client(data_dir: Path, fake: FakeModelClient) -> Iterator[TestClient]:
    app = create_app(Settings(data_dir=data_dir), model_client=fake)
    with TestClient(app) as test_client:
        try:
            yield test_client
        finally:
            fake.release()  # never shut down with the worker blocked in a held call


def create_run(
    client: TestClient,
    fields: list[dict] | str | None = None,
    files: list[tuple[str, bytes]] | None = None,
):
    if files is None:
        files = [(INVOICE_PDF.name, INVOICE_PDF.read_bytes())]
    data = {}
    if fields is not None:
        data["fields"] = fields if isinstance(fields, str) else json.dumps(fields)
    return client.post(
        "/v1/runs",
        data=data,
        files=[("files", (name, content, "application/pdf")) for name, content in files],
    )


def wait_for(client: TestClient, run_id: str, predicate, timeout: float = 5.0) -> dict:
    """Poll GET /v1/runs/{id} until predicate(run) is true."""
    deadline = time.monotonic() + timeout
    while True:
        run = client.get(f"/v1/runs/{run_id}").json()
        if predicate(run):
            return run
        if time.monotonic() > deadline:
            raise AssertionError(f"Timed out waiting on run {run_id}; last seen: {run}")
        time.sleep(0.02)


def wait_until(condition, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("Timed out waiting for condition")
        time.sleep(0.01)


def wait_for_state(client: TestClient, run_id: str, state: str) -> dict:
    return wait_for(client, run_id, lambda run: run["state"] == state)
