"""Ticket 07: exports and the output filter (ADR 0006, 0009, 0021)."""

import csv
import io
import json
import zipfile
from datetime import date
from decimal import Decimal

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from conftest import INVOICE_PDF, create_run, wait_for_state

from fieldwise.model_client import ModelClientError

PDF = INVOICE_PDF.read_bytes()
FIELDS = [
    {"name": "invoice_number", "required": True},
    {"name": "invoice_date", "type": "date"},
    {"name": "total", "type": "money"},
    {"name": "quantity", "type": "number"},
    {"name": "paid", "type": "boolean"},
    {"name": "products", "type": "list_of_text"},
    {"name": "vendor_name"},  # excluded at review
]


def out(value, source):
    return {"value": value, "page": 1, "source_text": source}


MARCH = {
    "invoice_number": out("INV/2023/03/0008", "Invoice INV/2023/03/0008"),
    "invoice_date": out("03/20/2023", "03/20/2023"),
    "total": out("$ 279.84", "Total $ 279.84"),
    "quantity": out("15.00", "15.00 g"),
    "paid": out("no", "paid: no"),  # fabricated quote -> unverified
    "products": out(["Office Chair", "Olive Oil"], "[FURN_7777] Office Chair"),
    "vendor_name": out("Azure Interior", "Azure Interior"),
    "bank_account": out("US1234567890", "Bank Account: US1234567890"),  # never defined
}
APRIL = {
    **MARCH,
    "invoice_date": out("03/04/2023", "03/20/2023"),  # ambiguous -> invalid, kept
    "total": out("$ 279.84", "Total $ 279.84"),
}


@pytest.fixture
def confirmed(client, fake) -> dict:
    fake.script("march.pdf", MARCH)
    fake.script("april.pdf", APRIL)
    fake.script("broken.pdf", ModelClientError("OpenRouter error (500): upstream failed"))
    run_id = create_run(
        client, FIELDS, files=[("march.pdf", PDF), ("april.pdf", PDF), ("broken.pdf", PDF)]
    ).json()["id"]
    wait_for_state(client, run_id, "ready_for_review")
    docs = {d["filename"]: d["id"] for d in client.get(f"/v1/runs/{run_id}").json()["documents"]}
    response = client.patch(
        f"/v1/runs/{run_id}/results",
        json={
            "edits": [{"document_id": docs["march.pdf"], "field": "quantity", "value": "16"}],
            "fields": {"vendor_name": {"included": False}},
        },
    )
    assert response.status_code == 200
    assert client.post(f"/v1/runs/{run_id}/confirm").status_code == 200
    return {"id": run_id, "docs": docs, "calls": len(fake.calls)}


def export(client, run, fmt):
    response = client.get(f"/v1/runs/{run['id']}/export", params={"format": fmt})
    assert response.status_code == 200, response.text
    return response


def unzip(response) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def read_csv(content: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(content.decode())))


EXPORTED = ["invoice_number", "invoice_date", "total", "quantity", "paid", "products"]


# --- guards -------------------------------------------------------------------


def test_an_unconfirmed_run_cannot_be_exported(client, fake):
    fake.script(INVOICE_PDF.name, MARCH)
    run_id = create_run(client, FIELDS).json()["id"]
    wait_for_state(client, run_id, "ready_for_review")

    response = client.get(f"/v1/runs/{run_id}/export", params={"format": "csv"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "run_not_confirmed"


def test_an_unknown_format_is_rejected(client, confirmed):
    response = client.get(f"/v1/runs/{confirmed['id']}/export", params={"format": "xlsx"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_format"


def test_exporting_an_unknown_run_is_not_found(client):
    assert client.get("/v1/runs/run_x/export").status_code == 404


# --- output filter ------------------------------------------------------------


@pytest.mark.parametrize("fmt", ["json", "csv", "parquet"])
def test_only_defined_and_included_fields_are_exported(client, confirmed, fmt):
    response = export(client, confirmed, fmt)
    files = {"export.json": response.content} if fmt == "json" else unzip(response)

    for name, blob in files.items():
        leaks = [b"Azure Interior", b"bank_account", b"US1234567890"]
        if name != "manifest.json":  # only the manifest may name the excluded field
            leaks.append(b"vendor_name")
        for leaked in leaks:
            assert leaked not in blob, (name, leaked)


def test_the_manifest_names_excluded_fields_but_no_values(client, confirmed):
    manifest = json.loads(unzip(export(client, confirmed, "csv"))["manifest.json"])

    assert [f["name"] for f in manifest["fields"]] == EXPORTED
    assert manifest["excluded_fields"] == ["vendor_name"]


@pytest.mark.parametrize("fmt", ["json", "csv", "parquet"])
def test_exports_never_call_the_model(client, fake, confirmed, fmt):
    export(client, confirmed, fmt)
    export(client, confirmed, fmt)

    assert len(fake.calls) == confirmed["calls"]


# --- JSON ---------------------------------------------------------------------


def test_json_has_one_object_per_document_with_value_and_lineage(client, confirmed):
    body = export(client, confirmed, "json")
    assert "attachment" in body.headers["content-disposition"]
    data = body.json()

    assert data["run_id"] == confirmed["id"]
    assert data["confirmed_at"]
    assert [f["name"] for f in data["fields"]] == EXPORTED
    march, april, broken = data["documents"]
    assert list(march["fields"]) == EXPORTED
    assert march["fields"]["total"] == {
        "value": "279.84",
        "status": "verified",
        "status_detail": None,
        "page": 1,
        "original_page": 1,
        "source_text": "Total $ 279.84",
        "original_value": "$ 279.84",
        "edited": False,
        "retried": False,
    }
    assert march["fields"]["quantity"]["value"] == 16
    assert march["fields"]["quantity"]["edited"] is True
    assert march["fields"]["quantity"]["original_value"] == "15.00"
    assert april["fields"]["invoice_date"]["value"] is None  # flagged and kept
    assert april["fields"]["invoice_date"]["status"] == "invalid"
    assert broken == {
        "document_id": confirmed["docs"]["broken.pdf"],
        "filename": "broken.pdf",
        "state": "failed",
        "error": "OpenRouter error (500): upstream failed",
        "fields": None,
    }


# --- CSV ----------------------------------------------------------------------


def test_csv_zip_has_main_lineage_and_manifest(client, confirmed):
    response = export(client, confirmed, "csv")

    assert response.headers["content-type"] == "application/zip"
    assert sorted(unzip(response)) == ["lineage.csv", "main.csv", "manifest.json"]


def test_csv_main_has_one_clean_row_per_document(client, confirmed):
    rows = read_csv(unzip(export(client, confirmed, "csv"))["main.csv"])

    assert list(rows[0]) == ["document_id", "filename", *EXPORTED]
    assert [r["filename"] for r in rows] == ["march.pdf", "april.pdf"]  # failed doc left out
    march, april = rows
    assert march["invoice_date"] == "2023-03-20"
    assert march["total"] == "279.84"
    assert march["quantity"] == "16"
    assert march["paid"] == "false"
    assert json.loads(march["products"]) == ["Office Chair", "Olive Oil"]
    assert april["invoice_date"] == ""  # invalid value exported as empty


def test_csv_lineage_has_a_row_per_document_and_field(client, confirmed):
    rows = read_csv(unzip(export(client, confirmed, "csv"))["lineage.csv"])

    assert len(rows) == 2 * len(EXPORTED)
    by_key = {(r["filename"], r["field"]): r for r in rows}
    total = by_key[("march.pdf", "total")]
    assert (total["status"], total["page"], total["source_text"]) == (
        "verified",
        "1",
        "Total $ 279.84",
    )
    assert total["original_value"] == "$ 279.84"
    assert by_key[("march.pdf", "quantity")]["edited"] == "true"
    assert by_key[("march.pdf", "paid")]["status"] == "unverified"
    april_date = by_key[("april.pdf", "invoice_date")]
    assert (april_date["status"], april_date["original_value"]) == ("invalid", "03/04/2023")
    assert "ambiguous" in april_date["status_detail"]


def test_the_manifest_lists_failed_documents(client, confirmed):
    manifest = json.loads(unzip(export(client, confirmed, "csv"))["manifest.json"])

    assert [d["filename"] for d in manifest["documents"]] == ["march.pdf", "april.pdf"]
    assert manifest["failed_documents"] == [
        {
            "document_id": confirmed["docs"]["broken.pdf"],
            "filename": "broken.pdf",
            "error": "OpenRouter error (500): upstream failed",
        }
    ]


# --- Parquet ------------------------------------------------------------------


def test_parquet_main_columns_are_typed(client, confirmed):
    files = unzip(export(client, confirmed, "parquet"))
    assert sorted(files) == ["lineage.parquet", "main.parquet", "manifest.json"]
    table = pq.read_table(io.BytesIO(files["main.parquet"]))

    schema = {f.name: f.type for f in table.schema}
    assert schema["invoice_number"] == pa.string()
    assert schema["invoice_date"] == pa.date32()
    assert schema["total"] == pa.decimal128(38, 2)
    assert schema["quantity"] == pa.float64()
    assert schema["paid"] == pa.bool_()
    assert schema["products"] == pa.list_(pa.string())
    assert table.column_names == ["document_id", "filename", *EXPORTED]

    march, april = table.to_pylist()
    assert march["invoice_date"] == date(2023, 3, 20)
    assert march["total"] == Decimal("279.84")
    assert march["quantity"] == 16.0
    assert march["paid"] is False
    assert march["products"] == ["Office Chair", "Olive Oil"]
    assert april["invoice_date"] is None


def test_parquet_lineage_is_typed(client, confirmed):
    table = pq.read_table(
        io.BytesIO(unzip(export(client, confirmed, "parquet"))["lineage.parquet"])
    )

    schema = {f.name: f.type for f in table.schema}
    assert schema["page"] == pa.int32()
    assert schema["edited"] == pa.bool_()
    assert table.num_rows == 2 * len(EXPORTED)
    edited = [r for r in table.to_pylist() if r["edited"]]
    assert [(r["filename"], r["field"], r["original_value"]) for r in edited] == [
        ("march.pdf", "quantity", "15.00")
    ]


# --- files --------------------------------------------------------------------


def test_repeated_exports_are_identical(client, confirmed):
    assert (
        export(client, confirmed, "parquet").content == export(client, confirmed, "parquet").content
    )


def test_exports_are_stored_with_the_run_and_deleted_with_it(client, confirmed, data_dir):
    export(client, confirmed, "csv")
    export(client, confirmed, "json")
    exports = data_dir / "exports" / confirmed["id"]
    assert sorted(p.name for p in exports.iterdir()) == [
        f"fieldwise_{confirmed['id']}.json",
        f"fieldwise_{confirmed['id']}_csv.zip",
    ]

    assert client.delete(f"/v1/runs/{confirmed['id']}").status_code == 204
    assert not exports.exists()
