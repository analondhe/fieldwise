"""Ticket 09: tokens and cost per document and per run, and MLflow traces (ADR 0012, 0023).

The fake model client reports 1,000 input tokens, 100 output tokens, and $0.003 per call.
"""

import json
from pathlib import Path

import mlflow
import pytest
from conftest import INVOICE_PDF, create_run, wait_for_state
from fastapi.testclient import TestClient
from test_retry import FIELDS, GOOD, SPLIT_QUOTE

from fieldwise.app import create_app
from fieldwise.config import Settings
from fieldwise.model_client import ModelClientError

ONE_CALL = {"model": "fake", "input_tokens": 1000, "output_tokens": 100, "cost_usd": 0.003}


def start(client, fake, *responses, files=None) -> str:
    fake.script(INVOICE_PDF.name, *responses)
    run_id = create_run(client, FIELDS, files=files).json()["id"]
    wait_for_state(client, run_id, "ready_for_review")
    return run_id


def test_a_document_reports_its_tokens_and_cost(client, fake):
    run_id = start(client, fake, GOOD)

    run = client.get(f"/v1/runs/{run_id}").json()
    results = client.get(f"/v1/runs/{run_id}/results").json()

    assert run["documents"][0]["usage"] == ONE_CALL
    assert results["documents"][0]["usage"] == ONE_CALL
    totals = {"input_tokens": 1000, "output_tokens": 100, "cost_usd": 0.003}
    assert run["usage"] == results["usage"] == totals


def test_the_retry_call_is_counted(client, fake):
    run_id = start(client, fake, {**GOOD, "invoice_date": SPLIT_QUOTE}, GOOD)

    usage = client.get(f"/v1/runs/{run_id}").json()["documents"][0]["usage"]

    assert len(fake.calls) == 2
    assert (usage["input_tokens"], usage["output_tokens"]) == (2000, 200)
    assert usage["cost_usd"] == pytest.approx(0.006)


def test_the_run_total_adds_up_documents_and_skips_failed_ones(client, fake):
    fake.script("second.pdf", GOOD)
    fake.script("broken.pdf", ModelClientError("boom"))
    pdf = INVOICE_PDF.read_bytes()
    files = [(INVOICE_PDF.name, pdf), ("second.pdf", pdf), ("broken.pdf", pdf)]

    run_id = start(client, fake, GOOD, files=files)
    run = client.get(f"/v1/runs/{run_id}").json()

    failed = next(d for d in run["documents"] if d["filename"] == "broken.pdf")
    assert failed["state"] == "failed"
    assert failed["usage"] == {k: None for k in ONE_CALL}
    assert run["usage"]["input_tokens"] == 2000
    assert run["usage"]["cost_usd"] == pytest.approx(0.006)
    listed = client.get("/v1/runs").json()["runs"][0]
    assert listed["cost_usd"] == pytest.approx(0.006)


def test_an_unknown_price_gives_no_cost_rather_than_zero(client, fake):
    fake.cost_usd = None

    run_id = start(client, fake, GOOD)
    run = client.get(f"/v1/runs/{run_id}").json()

    assert run["documents"][0]["usage"]["cost_usd"] is None
    assert run["documents"][0]["usage"]["input_tokens"] == 1000
    assert run["usage"]["cost_usd"] is None
    assert client.get("/v1/runs").json()["runs"][0]["cost_usd"] is None


# --- MLflow tracing ---


@pytest.fixture
def traced_client(data_dir: Path, fake, tmp_path: Path):
    uri = f"sqlite:///{tmp_path / 'mlflow.db'}"
    settings = Settings(data_dir=data_dir, mlflow_tracking_uri=uri, mlflow_experiment="test")
    with TestClient(create_app(settings, model_client=fake)) as test_client:
        yield test_client


def traces() -> list:
    mlflow.flush_trace_async_logging()
    experiment = mlflow.get_experiment_by_name("test")
    return mlflow.search_traces(locations=[experiment.experiment_id], return_type="list")


def children(trace, parent) -> dict:
    return {s.name: s for s in trace.data.spans if s.parent_id == parent.span_id}


def test_each_document_is_traced_with_calls_retry_checks_tokens_and_cost(traced_client, fake):
    run_id = start(traced_client, fake, {**GOOD, "invoice_date": SPLIT_QUOTE}, GOOD)
    document_id = traced_client.get(f"/v1/runs/{run_id}").json()["documents"][0]["id"]

    [trace] = traces()
    spans = {s.name: s for s in trace.data.spans}

    assert trace.info.tags["run_id"] == run_id
    assert trace.info.tags["document_id"] == document_id
    assert set(spans) == {
        "extract_document",
        "text_layer",
        "model_call",
        "checks",
        "check invoice_number",
        "check invoice_date",
        "check total",
        "retry",
        "model_call (retry)",
        "checks (retry)",
    }
    first_checks = children(trace, spans["checks"])
    retry_checks = children(trace, spans["checks (retry)"])
    assert first_checks["check invoice_date"].outputs["status"] == "unverified"
    assert first_checks["check invoice_date"].inputs["source_text"] == "Invoice Date: 03/20/2023"
    assert set(retry_checks) == {"check invoice_date"}
    assert retry_checks["check invoice_date"].outputs["status"] == "verified"
    assert spans["retry"].inputs == {"fields": ["invoice_date"]}
    assert spans["retry"].outputs == {"replaced_by_retry": ["invoice_date"]}
    assert "second attempt" not in spans["model_call"].inputs["prompt"]
    assert "second attempt" in spans["model_call (retry)"].inputs["prompt"]
    assert spans["model_call (retry)"].outputs == GOOD  # the model's raw answer

    call = spans["model_call"]
    assert call.attributes["mlflow.chat.tokenUsage"]["input_tokens"] == 1000
    assert call.attributes["mlflow.llm.cost"] == {"total_cost": 0.003}
    assert trace.info.token_usage["input_tokens"] == 2000
    root = spans["extract_document"]
    assert root.outputs["cost_usd"] == pytest.approx(0.006)
    assert root.outputs["statuses"]["invoice_date"] == "verified"


def test_traces_hold_no_pdf_content(traced_client, fake):
    start(traced_client, fake, GOOD)

    [trace] = traces()
    root = next(s for s in trace.data.spans if s.name == "extract_document")
    serialized = json.dumps([s.to_dict() for s in trace.data.spans])

    assert root.inputs["pdf_bytes"] == len(INVOICE_PDF.read_bytes())
    assert "%PDF" not in serialized
    assert "base64" not in serialized


def test_extraction_works_when_mlflow_is_unreachable(data_dir: Path, fake):
    settings = Settings(data_dir=data_dir, mlflow_tracking_uri="http://127.0.0.1:9")
    with TestClient(create_app(settings, model_client=fake)) as client:
        run_id = start(client, fake, GOOD)
        document = client.get(f"/v1/runs/{run_id}/results").json()["documents"][0]

    assert {v["status"] for v in document["values"].values()} == {"verified"}
    assert document["usage"]["cost_usd"] == 0.003
