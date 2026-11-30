"""Walking skeleton: create a run, poll it, read results — through the HTTP API only."""

from conftest import (
    INVOICE_FIELDS,
    INVOICE_PDF,
    create_run,
    wait_for,
    wait_for_state,
    wait_until,
)

from fieldwise.model_client import ModelClientError

INVOICE_EXTRACTION = {
    "invoice_number": {
        "value": "INV/2023/03/0008",
        "page": 1,
        "source_text": "Invoice INV/2023/03/0008",
    },
    "vendor_name": {"value": "Azure Interior", "page": 1, "source_text": "Azure Interior"},
    "total": {"value": "$ 279.84", "page": 1, "source_text": "Total $ 279.84"},
}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_happy_path_one_pdf_text_fields(client, fake):
    fake.script(INVOICE_PDF.name, INVOICE_EXTRACTION)

    response = create_run(client, INVOICE_FIELDS)

    assert response.status_code == 202
    run = response.json()
    assert run["id"].startswith("run_")
    assert run["state"] == "pending"
    assert run["progress"] == {"total": 1, "completed": 0, "failed": 0}
    assert [d["filename"] for d in run["documents"]] == [INVOICE_PDF.name]
    assert run["documents"][0]["page_count"] == 1
    assert [f["name"] for f in run["fields"]] == ["invoice_number", "vendor_name", "total"]

    done = wait_for_state(client, run["id"], "ready_for_review")
    assert done["progress"] == {"total": 1, "completed": 1, "failed": 0}
    assert done["documents"][0]["state"] == "done"

    results = client.get(f"/v1/runs/{run['id']}/results")
    assert results.status_code == 200
    body = results.json()
    assert body["fields"] == ["invoice_number", "vendor_name", "total"]
    [document] = body["documents"]
    assert document["filename"] == INVOICE_PDF.name
    assert document["values"] == {
        name: {
            **raw,
            "status": "verified",  # valid, and quoted from the real PDF text
            "status_detail": None,
            "retried": False,  # everything verified, so no retry call
            "edited": False,
            "original_value": raw["value"],
            "original_page": raw["page"],
        }
        for name, raw in INVOICE_EXTRACTION.items()
    }


def test_the_model_receives_only_the_defined_fields(client, fake):
    fake.script(INVOICE_PDF.name, INVOICE_EXTRACTION)

    run = create_run(client, INVOICE_FIELDS).json()
    wait_for_state(client, run["id"], "ready_for_review")

    assert [call.field_names for call in fake.calls] == [["invoice_number", "vendor_name", "total"]]


def test_undefined_keys_from_the_model_are_discarded(client, fake):
    fake.script(
        INVOICE_PDF.name,
        {
            **INVOICE_EXTRACTION,
            "bank_account": {"value": "US1234567890", "page": 1, "source_text": "US1234567890"},
            "notes": "anything",
        },
    )

    run = create_run(client, INVOICE_FIELDS).json()
    wait_for_state(client, run["id"], "ready_for_review")

    body = client.get(f"/v1/runs/{run['id']}/results").json()
    values = body["documents"][0]["values"]
    assert set(values) == {"invoice_number", "vendor_name", "total"}
    assert "US1234567890" not in str(body)


def test_fields_the_model_did_not_return_still_get_one_entry(client, fake):
    fake.script(
        INVOICE_PDF.name,
        {
            "invoice_number": INVOICE_EXTRACTION["invoice_number"],
            "vendor_name": "not an object",
        },
    )

    run = create_run(client, INVOICE_FIELDS).json()
    wait_for_state(client, run["id"], "ready_for_review")

    values = client.get(f"/v1/runs/{run['id']}/results").json()["documents"][0]["values"]
    empty = {
        "value": None,
        "status": "missing",
        "status_detail": None,
        "retried": True,  # missing fields are asked for once more
        "edited": False,
        "original_value": None,
        "page": None,
        "original_page": None,
        "source_text": None,
    }
    assert values["vendor_name"] == empty
    assert values["total"] == empty
    assert values["invoice_number"]["value"] == "INV/2023/03/0008"


def test_run_moves_pending_processing_ready_and_runs_are_processed_one_at_a_time(client, fake):
    fake.script(INVOICE_PDF.name, INVOICE_EXTRACTION)
    fake.hold()

    first = create_run(client, INVOICE_FIELDS).json()
    assert first["state"] == "pending"
    processing = wait_for(client, first["id"], lambda r: r["documents"][0]["state"] == "processing")
    assert processing["state"] == "processing"
    wait_until(lambda: len(fake.calls) == 1)  # the worker is now blocked inside the model call
    assert client.get(f"/v1/runs/{first['id']}/results").json()["error"]["code"] == "run_not_ready"

    second = create_run(client, INVOICE_FIELDS).json()
    assert client.get(f"/v1/runs/{second['id']}").json()["state"] == "pending"
    assert len(fake.calls) == 1  # the second run waits for the first

    fake.release()
    wait_for_state(client, first["id"], "ready_for_review")
    wait_for_state(client, second["id"], "ready_for_review")
    assert len(fake.calls) == 2


def test_a_model_failure_marks_the_document_failed_and_the_run_still_finishes(client, fake):
    fake.script(INVOICE_PDF.name, ModelClientError("Model API error (529): overloaded"))

    run = create_run(client, INVOICE_FIELDS).json()
    done = wait_for_state(client, run["id"], "ready_for_review")

    assert done["progress"] == {"total": 1, "completed": 1, "failed": 1}
    assert done["documents"][0]["state"] == "failed"
    assert done["documents"][0]["error"] == "Model API error (529): overloaded"
    document = client.get(f"/v1/runs/{run['id']}/results").json()["documents"][0]
    assert document["state"] == "failed"
    assert document["values"] is None


def test_uploaded_pdf_is_stored_in_the_data_directory(client, fake, data_dir):
    fake.script(INVOICE_PDF.name, INVOICE_EXTRACTION)

    run = create_run(client, INVOICE_FIELDS).json()

    stored = list((data_dir / "uploads").rglob("*.pdf"))
    assert [p.read_bytes() for p in stored] == [INVOICE_PDF.read_bytes()]
    assert run["id"] in stored[0].as_posix()


def test_unknown_run_is_not_found(client):
    for path in ("/v1/runs/run_missing", "/v1/runs/run_missing/results"):
        response = client.get(path)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "run_not_found"
