"""Ticket 11: demo mode replays recorded model answers; no uploads, no model key (ADR 0025)."""

import io
import json
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from conftest import INVOICE_PDF, create_run, wait_for_state
from fastapi.testclient import TestClient

from fieldwise.app import create_app
from fieldwise.config import Settings

DEMO_DIR = Path(__file__).parents[1] / "demo"
SAMPLE_IDS = {
    "azure_invoice",
    "musterhosting_invoice",
    "northwind_statement",
    "maple_court_lease",
    "nist_srm_2387",
}


@pytest.fixture
def demo(data_dir: Path) -> Iterator[TestClient]:
    # No model client is passed and no key is configured: demo mode must not need one.
    settings = Settings(data_dir=data_dir, demo=True, demo_dir=DEMO_DIR)
    with TestClient(create_app(settings)) as client:
        yield client


def start(client: TestClient, sample: str, fields: list[str] | None = None) -> dict:
    body = {"sample": sample} | ({"fields": fields} if fields is not None else {})
    response = client.post("/v1/demo/runs", json=body)
    assert response.status_code == 202, response.text
    return wait_for_state(client, response.json()["id"], "ready_for_review")


def test_demo_lists_the_recorded_samples(demo):
    info = demo.get("/v1/demo").json()

    assert info["enabled"] is True
    assert {s["id"] for s in info["samples"]} == SAMPLE_IDS
    invoice = next(s for s in info["samples"] if s["id"] == "azure_invoice")
    assert "line_items" in [f["name"] for f in invoice["fields"]]
    assert invoice["model"].startswith("qwen/")


def test_demo_mode_is_off_by_default(client):
    assert client.get("/v1/demo").json() == {"enabled": False, "samples": []}
    assert client.post("/v1/demo/runs", json={"sample": "azure_invoice"}).status_code == 404


def test_uploads_are_refused_in_demo_mode(demo):
    response = create_run(demo, [{"name": "total"}], [(INVOICE_PDF.name, INVOICE_PDF.read_bytes())])

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "demo_mode"


def test_a_demo_run_replays_the_recording_and_checks_it_for_real(demo):
    recording = json.loads((DEMO_DIR / "recordings" / "azure_invoice.json").read_text())

    run = start(demo, "azure_invoice")
    results = demo.get(f"/v1/runs/{run['id']}/results").json()
    [document] = results["documents"]

    assert document["state"] == "done"
    assert document["values"]["invoice_number"]["value"] == "INV/2023/03/0008"
    assert document["values"]["invoice_number"]["status"] == "verified"
    assert document["usage"]["model"].endswith("(recorded)")
    recorded_cost = (
        recording["first"]["usage"]["cost_usd"] + recording["retry"]["usage"]["cost_usd"]
    )
    assert document["usage"]["cost_usd"] == pytest.approx(recorded_cost)


def test_every_sample_replays_without_failing(demo):
    for sample in SAMPLE_IDS:
        run = start(demo, sample)
        assert run["documents"][0]["state"] == "done", sample


def test_fields_left_out_are_not_extracted(demo):
    run = start(demo, "azure_invoice", ["invoice_number", "total"])
    values = demo.get(f"/v1/runs/{run['id']}/results").json()["documents"][0]["values"]

    # The recording has every field; the output filter keeps only the chosen ones.
    assert set(values) == {"invoice_number", "total"}


def test_only_recorded_fields_and_known_samples_can_be_used(demo):
    unknown_field = demo.post("/v1/demo/runs", json={"sample": "azure_invoice", "fields": ["iban"]})
    no_fields = demo.post("/v1/demo/runs", json={"sample": "azure_invoice", "fields": []})
    unknown_sample = demo.post("/v1/demo/runs", json={"sample": "passport"})

    assert unknown_field.status_code == 422
    assert unknown_field.json()["error"]["code"] == "unknown_demo_fields"
    assert no_fields.json()["error"]["code"] == "no_fields"
    assert unknown_sample.status_code == 404


def test_a_demo_run_can_be_reviewed_confirmed_and_exported(demo):
    run = start(demo, "maple_court_lease")

    edit = demo.patch(
        f"/v1/runs/{run['id']}/results",
        json={
            "edits": [
                {"document_id": run["documents"][0]["id"], "field": "tenant", "value": "R. Sample"}
            ]
        },
    )
    confirm = demo.post(f"/v1/runs/{run['id']}/confirm")
    export = demo.get(f"/v1/runs/{run['id']}/export", params={"format": "csv"})

    assert edit.status_code == 200, edit.text
    assert confirm.status_code == 200
    assert export.status_code == 200
    assert "main.csv" in zipfile.ZipFile(io.BytesIO(export.content)).namelist()


def test_the_sample_pdf_can_be_viewed(demo):
    response = demo.get("/v1/demo/samples/northwind_statement/pdf")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")


def test_old_demo_runs_are_pruned(data_dir: Path):
    settings = Settings(data_dir=data_dir, demo=True, demo_dir=DEMO_DIR, demo_max_runs=2)
    with TestClient(create_app(settings)) as client:
        ids = [start(client, "northwind_statement")["id"] for _ in range(3)]
        listed = [r["id"] for r in client.get("/v1/runs").json()["runs"]]

    assert listed == [ids[2], ids[1]]
