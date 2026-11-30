"""Ticket 06: review — edits, field selection, confirmation (ADR 0020)."""

import pytest
from conftest import INVOICE_PDF, create_run, wait_for_state

FIELDS = [
    {"name": "invoice_number", "required": True},
    {"name": "invoice_date", "type": "date"},
    {"name": "total", "type": "money"},
    {"name": "terms", "allowed_values": ["Net 15", "Net 30"]},
]
OUTPUT = {
    "invoice_number": {
        "value": "INV/2023/03/0008",
        "page": 1,
        "source_text": "Invoice INV/2023/03/0008",
    },
    "invoice_date": {"value": "03/04/2023", "page": 1, "source_text": "03/20/2023"},  # invalid
    "total": {"value": "$ 279.84", "page": 1, "source_text": "Total $ 279.84"},
    # terms missing
}


@pytest.fixture
def run(client, fake) -> dict:
    """A run that is ready for review, with one document."""
    fake.script(INVOICE_PDF.name, OUTPUT)
    run_id = create_run(client, FIELDS).json()["id"]
    wait_for_state(client, run_id, "ready_for_review")
    results = client.get(f"/v1/runs/{run_id}/results").json()
    return {"id": run_id, "doc": results["documents"][0]["id"]}


def patch(client, run, **body):
    return client.patch(f"/v1/runs/{run['id']}/results", json=body)


def edit(run, field, value=None, **extra):
    return {"document_id": run["doc"], "field": field, "value": value, **extra}


def value(response, field):
    return response.json()["documents"][0]["values"][field]


# --- edits --------------------------------------------------------------------


def test_a_valid_edit_is_normalized_unverified_and_flagged_edited(client, run):
    response = patch(client, run, edits=[edit(run, "invoice_date", "03/20/2023")])

    assert response.status_code == 200
    date = value(response, "invoice_date")
    assert date["value"] == "2023-03-20"
    assert date["status"] == "unverified"
    assert date["edited"] is True
    assert date["status_detail"] == "Edited by a reviewer; not checked against the document."


def test_an_edit_keeps_the_models_lineage(client, run):
    date = value(
        patch(client, run, edits=[edit(run, "invoice_date", "2023-03-20")]), "invoice_date"
    )

    assert date["original_value"] == "03/04/2023"
    assert date["source_text"] == "03/20/2023"
    assert date["page"] == 1


@pytest.mark.parametrize(
    ("field", "typed", "reason"),
    [
        ("invoice_date", "next Tuesday", "is not a date"),
        ("invoice_date", "03/04/2023", "ambiguous"),
        ("total", "lots", "is not an amount of money"),
        ("terms", "Net 60", "not one of the allowed values"),
    ],
)
def test_edits_are_re_validated_and_bad_ones_are_invalid(client, run, field, typed, reason):
    cell = value(patch(client, run, edits=[edit(run, field, typed)]), field)

    assert cell["status"] == "invalid"
    assert cell["edited"] is True
    assert reason in cell["status_detail"]


def test_an_edit_can_fill_a_missing_value(client, run):
    cell = value(patch(client, run, edits=[edit(run, "terms", "net 15")]), "terms")

    assert (cell["status"], cell["value"], cell["edited"]) == ("unverified", "Net 15", True)


def test_clearing_a_value_makes_it_missing(client, run):
    cell = value(patch(client, run, edits=[edit(run, "total", "")]), "total")

    assert (cell["status"], cell["value"], cell["edited"]) == ("missing", None, True)


def test_a_revert_restores_the_models_value_and_status(client, run):
    patch(client, run, edits=[edit(run, "total", "300.00")])

    cell = value(patch(client, run, edits=[edit(run, "total", revert=True)]), "total")

    assert cell["value"] == "279.84"
    assert cell["status"] == "verified"
    assert cell["edited"] is False
    assert cell["status_detail"] is None


def test_edits_are_logged_with_model_value_input_and_correction(client, run):
    patch(client, run, edits=[edit(run, "invoice_date", "03/20/2023")])
    patch(client, run, edits=[edit(run, "total", "300")])
    patch(client, run, edits=[edit(run, "total", revert=True)])

    edits = client.get(f"/v1/runs/{run['id']}/edits").json()["edits"]

    assert [(e["field"], e["model_value"], e["input"], e["corrected_value"]) for e in edits] == [
        ("invoice_date", "03/04/2023", "03/20/2023", "2023-03-20"),
        ("total", "$ 279.84", "300", "300"),
        ("total", "$ 279.84", None, "279.84"),
    ]
    assert [e["reverted"] for e in edits] == [False, False, True]
    assert edits[0]["filename"] == INVOICE_PDF.name


def test_a_bad_change_rejects_the_whole_patch(client, run):
    response = patch(
        client,
        run,
        edits=[
            edit(run, "invoice_date", "03/20/2023"),
            edit(run, "unknown_field", "x"),
            {"document_id": "doc_nope", "field": "total", "value": "1"},
        ],
        fields={"nope": {"included": False}},
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_review_changes"
    assert [d["message"] for d in error["details"]] == [
        "No such field in this run.",
        "No such document in this run.",
        "No such field in this run.",
    ]
    date = client.get(f"/v1/runs/{run['id']}/results").json()["documents"][0]["values"]
    assert date["invoice_date"]["edited"] is False  # nothing was applied
    assert client.get(f"/v1/runs/{run['id']}/edits").json()["edits"] == []


def test_a_failed_document_cannot_be_edited(client, fake):
    from fieldwise.model_client import ModelClientError

    fake.script(INVOICE_PDF.name, ModelClientError("boom"))
    run_id = create_run(client, FIELDS).json()["id"]
    wait_for_state(client, run_id, "ready_for_review")
    doc = client.get(f"/v1/runs/{run_id}").json()["documents"][0]["id"]

    response = client.patch(
        f"/v1/runs/{run_id}/results",
        json={"edits": [{"document_id": doc, "field": "total", "value": "1"}]},
    )

    assert response.status_code == 422
    assert "failed" in response.json()["error"]["details"][0]["message"]


# --- field selection ----------------------------------------------------------


def test_fields_start_included_and_can_be_excluded_and_included_again(client, run):
    first = client.get(f"/v1/runs/{run['id']}/results").json()
    assert first["field_selection"] == dict.fromkeys(first["fields"], True)

    excluded = patch(client, run, fields={"terms": {"included": False}}).json()
    assert excluded["field_selection"]["terms"] is False
    included = client.get(f"/v1/runs/{run['id']}").json()["fields"]
    assert [(f["name"], f["included"]) for f in included][-1] == ("terms", False)

    again = patch(client, run, fields={"terms": {"included": True}}).json()
    assert again["field_selection"]["terms"] is True


def test_excluded_fields_keep_their_values(client, run):
    response = patch(client, run, fields={"total": {"included": False}})

    assert value(response, "total")["value"] == "279.84"


# --- confirmation -------------------------------------------------------------


def test_confirm_freezes_the_run(client, run):
    patch(client, run, fields={"terms": {"included": False}})

    response = client.post(f"/v1/runs/{run['id']}/confirm")

    assert response.status_code == 200
    confirmed = response.json()
    assert confirmed["state"] == "confirmed"
    assert confirmed["confirmed_at"]
    assert client.get(f"/v1/runs/{run['id']}/results").json()["state"] == "confirmed"


def test_flagged_values_can_be_confirmed(client, run):
    # invoice_date is invalid and terms missing; the user may still confirm (story 35).
    assert client.post(f"/v1/runs/{run['id']}/confirm").status_code == 200


def test_edits_and_selection_are_rejected_after_confirm(client, run):
    client.post(f"/v1/runs/{run['id']}/confirm")

    for body in (
        {"edits": [edit(run, "total", "1")]},
        {"fields": {"total": {"included": False}}},
    ):
        response = client.patch(f"/v1/runs/{run['id']}/results", json=body)
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "run_confirmed"
    assert value(client.get(f"/v1/runs/{run['id']}/results"), "total")["value"] == "279.84"


def test_confirming_twice_is_rejected(client, run):
    client.post(f"/v1/runs/{run['id']}/confirm")

    response = client.post(f"/v1/runs/{run['id']}/confirm")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "run_already_confirmed"


def test_a_run_needs_at_least_one_included_field_to_confirm(client, run):
    patch(client, run, fields={f["name"]: {"included": False} for f in FIELDS})

    response = client.post(f"/v1/runs/{run['id']}/confirm")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "no_fields_selected"
    assert client.get(f"/v1/runs/{run['id']}").json()["state"] == "ready_for_review"


def test_a_run_still_processing_cannot_be_reviewed_or_confirmed(client, fake):
    fake.script(INVOICE_PDF.name, OUTPUT)
    fake.hold()
    run_id = create_run(client, FIELDS).json()["id"]
    wait_for_state(client, run_id, "processing")

    edit_response = client.patch(f"/v1/runs/{run_id}/results", json={"fields": {}})
    confirm_response = client.post(f"/v1/runs/{run_id}/confirm")

    assert edit_response.status_code == 409
    assert edit_response.json()["error"]["code"] == "run_not_ready"
    assert confirm_response.status_code == 409
    assert confirm_response.json()["error"]["code"] == "run_not_ready"
    fake.release()


def test_unknown_runs_are_not_found(client):
    assert client.patch("/v1/runs/run_x/results", json={}).status_code == 404
    assert client.post("/v1/runs/run_x/confirm").status_code == 404
    assert client.get("/v1/runs/run_x/edits").status_code == 404
