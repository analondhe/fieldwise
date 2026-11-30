"""Ticket 05: multi-document runs, run list, and deletion."""

import pytest
from conftest import INVOICE_FIELDS, INVOICE_PDF, create_run, wait_for, wait_for_state

from fieldwise.model_client import ModelClientError

PDF = INVOICE_PDF.read_bytes()
VERIFIED = {
    "invoice_number": {
        "value": "INV/2023/03/0008",
        "page": 1,
        "source_text": "Invoice INV/2023/03/0008",
    },
    "vendor_name": {"value": "Azure Interior", "page": 1, "source_text": "Azure Interior"},
    "total": {"value": "$ 279.84", "page": 1, "source_text": "Total $ 279.84"},
}


def pdfs(count: int) -> list[tuple[str, bytes]]:
    return [(f"invoice_{i:02d}.pdf", PDF) for i in range(1, count + 1)]


def script_all(fake, files, output=VERIFIED):
    for name, _ in files:
        fake.script(name, output)


# --- limits and rejection -----------------------------------------------------


def test_a_run_accepts_twenty_pdfs(client, fake):
    files = pdfs(20)
    script_all(fake, files)

    response = create_run(client, INVOICE_FIELDS, files=files)

    assert response.status_code == 202
    run = response.json()
    assert run["progress"] == {"total": 20, "completed": 0, "failed": 0}
    assert [d["filename"] for d in run["documents"]] == [name for name, _ in files]
    done = wait_for_state(client, run["id"], "ready_for_review")
    assert done["progress"] == {"total": 20, "completed": 20, "failed": 0}


def test_more_than_twenty_pdfs_are_rejected(client, fake, data_dir):
    response = create_run(client, INVOICE_FIELDS, files=pdfs(21))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "too_many_files"
    assert "got 21" in response.json()["error"]["message"]
    assert fake.calls == []
    assert list((data_dir / "uploads").rglob("*.pdf")) == []


def test_one_bad_file_rejects_the_whole_upload_and_every_problem_is_named(client, data_dir):
    files = [
        ("a.pdf", PDF),
        ("notes.txt", b"hello"),
        ("b.pdf", PDF),
        ("broken.pdf", PDF[:200]),
    ]

    response = create_run(client, INVOICE_FIELDS, files=files)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "non_pdf_file"
    assert error["message"].startswith("2 files can't be used, so nothing was uploaded")
    assert [(d["index"], d["filename"], d["code"]) for d in error["details"]] == [
        (1, "notes.txt", "non_pdf_file"),
        (3, "broken.pdf", "unreadable_pdf"),
    ]
    assert client.get("/v1/runs").json()["runs"] == []
    assert list((data_dir / "uploads").rglob("*")) == []


# --- processing ---------------------------------------------------------------


def test_documents_are_processed_one_at_a_time_in_upload_order(client, fake):
    files = pdfs(3)
    script_all(fake, files)
    fake.hold()

    run_id = create_run(client, INVOICE_FIELDS, files=files).json()["id"]
    run = wait_for(client, run_id, lambda r: r["documents"][0]["state"] == "processing")

    assert [d["state"] for d in run["documents"]] == ["processing", "pending", "pending"]
    assert run["progress"]["completed"] == 0

    fake.release()
    wait_for_state(client, run_id, "ready_for_review")
    assert [c.filename for c in fake.calls] == [name for name, _ in files]


def test_progress_counts_documents_as_they_finish(client, fake):
    files = pdfs(2)
    script_all(fake, files)
    fake.hold()

    run_id = create_run(client, INVOICE_FIELDS, files=files).json()["id"]
    wait_for(client, run_id, lambda r: r["documents"][0]["state"] == "processing")
    fake.release()

    seen = set()
    run = wait_for(
        client,
        run_id,
        lambda r: seen.add(r["progress"]["completed"]) or r["state"] == "ready_for_review",
    )
    assert run["progress"] == {"total": 2, "completed": 2, "failed": 0}
    assert seen <= {0, 1, 2}


def test_a_failed_document_does_not_stop_the_run(client, fake):
    files = pdfs(3)
    script_all(fake, files)
    fake.script("invoice_02.pdf", ModelClientError("OpenRouter error (500): upstream failed"))

    run_id = create_run(client, INVOICE_FIELDS, files=files).json()["id"]
    run = wait_for_state(client, run_id, "ready_for_review")

    assert [d["state"] for d in run["documents"]] == ["done", "failed", "done"]
    assert run["documents"][1]["error"] == "OpenRouter error (500): upstream failed"
    assert run["progress"] == {"total": 3, "completed": 3, "failed": 1}

    results = client.get(f"/v1/runs/{run_id}/results").json()["documents"]
    assert [d["values"] is not None for d in results] == [True, False, True]
    assert results[0]["values"]["total"]["status"] == "verified"


def test_results_cover_every_document_with_one_entry_per_field(client, fake):
    files = pdfs(2)
    fake.script("invoice_01.pdf", VERIFIED)
    fake.script("invoice_02.pdf", {"total": VERIFIED["total"]})

    run_id = create_run(client, INVOICE_FIELDS, files=files).json()["id"]
    wait_for_state(client, run_id, "ready_for_review")
    documents = client.get(f"/v1/runs/{run_id}/results").json()["documents"]

    assert [d["filename"] for d in documents] == ["invoice_01.pdf", "invoice_02.pdf"]
    for document in documents:
        assert list(document["values"]) == ["invoice_number", "vendor_name", "total"]
    assert documents[1]["values"]["invoice_number"]["status"] == "missing"


# --- run list -----------------------------------------------------------------


def test_the_run_list_shows_runs_newest_first_with_progress(client, fake):
    script_all(fake, pdfs(3))
    first = create_run(client, INVOICE_FIELDS, files=pdfs(1)).json()["id"]
    wait_for_state(client, first, "ready_for_review")
    second = create_run(client, INVOICE_FIELDS[:2], files=pdfs(3)).json()["id"]
    wait_for_state(client, second, "ready_for_review")

    runs = client.get("/v1/runs").json()["runs"]

    assert [r["id"] for r in runs] == [second, first]
    assert runs[0]["progress"] == {"total": 3, "completed": 3, "failed": 0}
    assert runs[0]["field_count"] == 2
    assert runs[0]["first_filename"] == "invoice_01.pdf"
    assert runs[0]["state"] == "ready_for_review"


def test_the_run_list_is_empty_at_first(client):
    assert client.get("/v1/runs").json() == {"runs": []}


# --- deletion -----------------------------------------------------------------


def test_deleting_a_run_removes_its_rows_and_files(client, fake, data_dir):
    files = pdfs(2)
    script_all(fake, files)
    keep = create_run(client, INVOICE_FIELDS, files=pdfs(1)).json()["id"]
    run_id = create_run(client, INVOICE_FIELDS, files=files).json()["id"]
    wait_for_state(client, run_id, "ready_for_review")
    assert len(list((data_dir / "uploads" / run_id).glob("*.pdf"))) == 2

    response = client.delete(f"/v1/runs/{run_id}")

    assert response.status_code == 204
    assert client.get(f"/v1/runs/{run_id}").status_code == 404
    assert client.get(f"/v1/runs/{run_id}/results").status_code == 404
    assert [r["id"] for r in client.get("/v1/runs").json()["runs"]] == [keep]
    assert not (data_dir / "uploads" / run_id).exists()
    assert (data_dir / "uploads" / keep).exists()


def test_deleting_removes_the_runs_exports_too(client, fake, data_dir):
    script_all(fake, pdfs(1))
    run_id = create_run(client, INVOICE_FIELDS, files=pdfs(1)).json()["id"]
    wait_for_state(client, run_id, "ready_for_review")
    exports = data_dir / "exports" / run_id  # exports land here from ticket 07
    exports.mkdir(parents=True)
    (exports / "main.csv").write_text("document_id\n")

    assert client.delete(f"/v1/runs/{run_id}").status_code == 204
    assert not exports.exists()


def test_a_run_that_is_being_processed_cannot_be_deleted(client, fake, data_dir):
    script_all(fake, pdfs(1))
    fake.hold()
    run_id = create_run(client, INVOICE_FIELDS, files=pdfs(1)).json()["id"]
    wait_for_state(client, run_id, "processing")

    response = client.delete(f"/v1/runs/{run_id}")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "run_in_progress"
    assert (data_dir / "uploads" / run_id).exists()
    fake.release()
    wait_for_state(client, run_id, "ready_for_review")
    assert client.delete(f"/v1/runs/{run_id}").status_code == 204


def test_a_queued_run_can_be_deleted_and_is_never_processed(client, fake):
    script_all(fake, pdfs(1))
    fake.hold()
    busy = create_run(client, INVOICE_FIELDS, files=pdfs(1)).json()["id"]
    wait_for_state(client, busy, "processing")
    queued = create_run(client, INVOICE_FIELDS, files=pdfs(1)).json()["id"]

    assert client.delete(f"/v1/runs/{queued}").status_code == 204
    fake.release()
    wait_for_state(client, busy, "ready_for_review")
    assert len(fake.calls) == 1


@pytest.mark.parametrize("run_id", ["run_missing", "../uploads"])
def test_deleting_an_unknown_run_is_not_found(client, run_id):
    response = client.delete(f"/v1/runs/{run_id}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] in ("run_not_found", "not_found")
