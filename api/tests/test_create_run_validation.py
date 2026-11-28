"""Structured errors when creating a run."""

import pytest
from conftest import INVOICE_FIELDS, INVOICE_PDF, create_run


def error_code(response) -> str:
    assert response.status_code == 422, response.text
    return response.json()["error"]["code"]


@pytest.mark.parametrize(
    "fields",
    [
        None,
        "not json",
        "[]",
        '{"name": "total"}',
        [{"name": ""}],
        [{"name": "has space"}],
        [{"name": "total"}, {"name": "Total"}],
        [{"name": "total", "type": "number"}],  # scalar types arrive in ticket 02
        [{"name": "total", "unknown_key": 1}],
    ],
    ids=[
        "missing",
        "not-json",
        "empty-list",
        "not-a-list",
        "empty-name",
        "bad-name",
        "duplicate-name",
        "unsupported-type",
        "unknown-key",
    ],
)
def test_invalid_field_definitions_are_rejected(client, fake, fields):
    response = create_run(client, fields)

    assert error_code(response) == "invalid_field_definitions"
    assert response.json()["error"]["message"]
    assert fake.calls == []


def test_duplicate_names_are_reported_with_their_position(client):
    response = create_run(client, [{"name": "total"}, {"name": "Total"}])

    assert response.json()["error"]["details"] == [
        {"index": 1, "loc": ["name"], "message": "Duplicate field name."}
    ]


def test_no_files(client):
    assert error_code(create_run(client, INVOICE_FIELDS, files=[])) == "no_files"


def test_too_many_files(client):
    pdf = INVOICE_PDF.read_bytes()
    response = create_run(client, INVOICE_FIELDS, files=[("a.pdf", pdf), ("b.pdf", pdf)])

    assert error_code(response) == "too_many_files"


def test_non_pdf_file(client):
    response = create_run(client, INVOICE_FIELDS, files=[("notes.txt", b"hello")])

    assert error_code(response) == "non_pdf_file"
    assert "notes.txt" in response.json()["error"]["message"]


def test_unreadable_pdf(client):
    corrupt = INVOICE_PDF.read_bytes()[:200]
    response = create_run(client, INVOICE_FIELDS, files=[("broken.pdf", corrupt)])

    assert error_code(response) == "unreadable_pdf"


def test_rejected_runs_are_not_created(client, data_dir):
    create_run(client, INVOICE_FIELDS, files=[("notes.txt", b"hello")])

    assert list((data_dir / "uploads").rglob("*")) == []
