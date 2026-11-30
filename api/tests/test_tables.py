"""Ticket 08: table fields — definitions, per-cell checks, row edits, exports (ADR 0022)."""

import csv
import io
import json
import zipfile
from decimal import Decimal

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from conftest import INVOICE_PDF, create_run, wait_for_state

LINE_ITEMS = {
    "name": "line_items",
    "type": "table",
    "description": "One row per invoice line",
    "sub_fields": [
        {"name": "description", "required": True},
        {"name": "quantity", "type": "number"},
        {"name": "unit_price", "type": "money"},
        {"name": "note"},  # optional; blank on these lines
    ],
}
FIELDS = [{"name": "invoice_number"}, LINE_ITEMS]
INVOICE_NUMBER = {
    "value": "INV/2023/03/0008",
    "page": 1,
    "source_text": "Invoice INV/2023/03/0008",
}
CHAIR_LINE = "[FURN_7777] Office Chair 1.00 Units 70.00 0.00 15.00% $ 70.00"
TRUFFLE_LINE = "[LUX_TRF] Luxury Truffles 15.00 g 10.00 0.00 $ 150.00"


def row(description, quantity, unit_price, source_text, page=1, **extra):
    cells = {"description": description, "quantity": quantity, "unit_price": unit_price}
    return {"cells": {"note": None, **cells, **extra}, "page": page, "source_text": source_text}


GOOD_ROWS = [
    row("Office Chair", "1.00", "70.00", CHAIR_LINE),
    row("Luxury Truffles", "15.00", "10.00", TRUFFLE_LINE),
]


def output(rows):
    return {"invoice_number": INVOICE_NUMBER, "line_items": {"rows": rows}}


def run(client, fake, *responses, fields=FIELDS, filename=INVOICE_PDF.name) -> dict:
    fake.script(filename, *responses)
    run_id = create_run(client, fields).json()["id"]
    wait_for_state(client, run_id, "ready_for_review")
    results = client.get(f"/v1/runs/{run_id}/results").json()
    document = results["documents"][0]
    return {"id": run_id, "doc": document["id"], "values": document["values"]}


def table(r) -> dict:
    return r["values"]["line_items"]


def cell_statuses(value) -> list[dict[str, str]]:
    return [{k: c["status"] for k, c in r["cells"].items()} for r in value["value"]]


# --- definitions --------------------------------------------------------------


@pytest.mark.parametrize(
    ("sub_fields", "message"),
    [
        (None, "at least one sub-field"),
        ([], "at least one sub-field"),
        ([{"name": "tags", "type": "list_of_text"}], "no lists or nested tables"),
        (
            [{"name": "inner", "type": "table", "sub_fields": [{"name": "x"}]}],
            "no lists or nested tables",
        ),
        ([{"name": "qty"}, {"name": "QTY"}], "Duplicate sub-field name"),
    ],
)
def test_invalid_table_definitions_are_rejected(client, sub_fields, message):
    field = {"name": "items", "type": "table"}
    if sub_fields is not None:
        field["sub_fields"] = sub_fields
    response = create_run(client, [field])

    assert response.status_code == 422
    [detail] = response.json()["error"]["details"]
    assert message in detail["message"]


def test_a_sub_field_definition_is_validated_like_a_field(client):
    response = create_run(
        client, [{"name": "items", "type": "table", "sub_fields": [{"name": "bad name"}]}]
    )

    assert response.status_code == 422
    [detail] = response.json()["error"]["details"]
    assert detail["loc"][:2] == ["sub_fields", 0]


def test_only_tables_have_sub_fields(client):
    response = create_run(client, [{"name": "total", "sub_fields": [{"name": "x"}]}])

    assert response.status_code == 422
    assert "Only table fields" in response.json()["error"]["details"][0]["message"]


def test_the_run_keeps_the_table_definition(client, fake):
    fake.script(INVOICE_PDF.name, output(GOOD_ROWS))
    run_id = create_run(client, FIELDS).json()["id"]

    fields = client.get(f"/v1/runs/{run_id}").json()["fields"]
    assert fields[1]["type"] == "table"
    assert [s["name"] for s in fields[1]["sub_fields"]] == [
        "description",
        "quantity",
        "unit_price",
        "note",
    ]
    assert fields[1]["sub_fields"][0]["required"] is True


def test_the_model_is_asked_for_rows_with_page_and_source_text(client, fake):
    run(client, fake, output(GOOD_ROWS))

    schema = fake.calls[0].json_schema["properties"]["line_items"]
    row_schema = schema["properties"]["rows"]["items"]
    assert set(row_schema["required"]) == {"cells", "page", "source_text"}
    assert row_schema["properties"]["cells"]["required"] == [
        "description",
        "quantity",
        "unit_price",
        "note",
    ]
    assert row_schema["properties"]["cells"]["additionalProperties"] is False


# --- extraction and checks ----------------------------------------------------


def test_rows_are_normalized_and_every_cell_is_verified(client, fake):
    r = run(client, fake, output(GOOD_ROWS))
    items = table(r)

    assert items["status"] == "verified"
    assert items["status_detail"] == "2 rows; every cell verified."
    assert len(fake.calls) == 1  # nothing to retry
    first = items["value"][0]
    assert first["values"] == {
        "description": "Office Chair",
        "quantity": 1,
        "unit_price": "70.00",
        "note": None,
    }
    assert first["page"] == 1
    assert first["source_text"] == CHAIR_LINE
    assert first["original_values"]["quantity"] == "1.00"


def test_blank_optional_cells_do_not_lower_the_table_status(client, fake):
    items = table(run(client, fake, output(GOOD_ROWS)))

    assert items["value"][0]["cells"]["note"]["status"] == "missing"
    assert items["status"] == "verified"


def test_the_table_status_is_the_worst_of_its_cells(client, fake):
    rows = [
        row("Office Chair", "1.00", "70.00", CHAIR_LINE),
        row("Luxury Truffles", "15.00", "12.00", TRUFFLE_LINE),  # 12.00 isn't on the line
    ]
    items = table(run(client, fake, output(rows)))

    assert cell_statuses(items)[1]["unit_price"] == "unverified"
    assert cell_statuses(items)[1]["description"] == "verified"
    assert items["status"] == "unverified"
    assert items["status_detail"].startswith("Row 2, unit_price: The value “12.00” does not")


def test_an_invalid_cell_makes_the_table_invalid(client, fake):
    rows = [row("Office Chair", "one", "70.00", CHAIR_LINE)]
    items = table(run(client, fake, output(rows)))

    assert cell_statuses(items)[0]["quantity"] == "invalid"
    assert items["value"][0]["values"]["quantity"] is None
    assert items["status"] == "invalid"


def test_a_blank_required_cell_makes_the_table_missing(client, fake):
    rows = [row(None, "1.00", "70.00", CHAIR_LINE)]
    items = table(run(client, fake, output(rows)))

    assert cell_statuses(items)[0]["description"] == "missing"
    assert items["status"] == "missing"
    assert "Row 1, description" in items["status_detail"]


def test_a_table_with_no_rows_is_missing(client, fake):
    items = table(run(client, fake, output([])))

    assert items["status"] == "missing"
    assert items["value"] is None


def test_blank_rows_and_undefined_sub_fields_are_dropped(client, fake):
    rows = [
        row("Office Chair", "1.00", "70.00", CHAIR_LINE, sku="FURN_7777"),
        row(None, None, None, ""),
    ]
    items = table(run(client, fake, output(rows)))

    assert len(items["value"]) == 1
    assert "sku" not in items["value"][0]["values"]
    assert "sku" not in json.dumps(items)


def test_a_row_quote_found_on_another_page_corrects_the_row_page(client, fake):
    rows = [row("Office Chair", "1.00", "70.00", CHAIR_LINE, page=2)]
    items = table(run(client, fake, output(rows)))

    assert items["value"][0]["page"] == 1
    assert items["value"][0]["original_page"] == 2


# --- retry --------------------------------------------------------------------


def test_an_unverified_table_is_retried_with_its_reason(client, fake):
    bad = [row("Office Chair", "1.00", "70.00", "Office Chair 1 unit at 70")]
    r = run(client, fake, output(bad), {"line_items": {"rows": GOOD_ROWS}})

    assert fake.calls[1].field_names == ["line_items"]
    hint = fake.calls[1].hints["line_items"]
    assert "Row 1, description: The source text was not found" in hint
    assert "that row's own single line" in hint
    assert table(r)["status"] == "verified"
    assert table(r)["retried"] is True


def test_a_retry_with_the_same_status_but_more_verified_cells_wins(client, fake):
    first = [
        row("Office Chair", "1.00", "99.00", CHAIR_LINE),
        row("Luxury Truffles", "15.00", "99.00", TRUFFLE_LINE),
    ]
    second = [
        row("Office Chair", "1.00", "70.00", CHAIR_LINE),
        row("Luxury Truffles", "15.00", "99.00", TRUFFLE_LINE),
    ]
    items = table(run(client, fake, output(first), {"line_items": {"rows": second}}))

    assert items["status"] == "unverified"
    assert items["value"][0]["values"]["unit_price"] == "70.00"


def test_a_worse_retry_is_ignored(client, fake):
    first = [row("Office Chair", "1.00", "99.00", CHAIR_LINE)]
    items = table(run(client, fake, output(first), {"line_items": {"rows": []}}))

    assert items["status"] == "unverified"
    assert len(items["value"]) == 1


# --- review: row edits --------------------------------------------------------


@pytest.fixture
def reviewed(client, fake) -> dict:
    return run(client, fake, output(GOOD_ROWS))


def edit_rows(client, r, rows):
    return client.patch(
        f"/v1/runs/{r['id']}/results",
        json={"edits": [{"document_id": r["doc"], "field": "line_items", "value": rows}]},
    )


def as_edit(value, **changes) -> list[dict]:
    """The current rows as an edit payload, with `changes` = {(row, sub): new value}."""
    rows = []
    for index, r in enumerate(value["value"]):
        cells = {k: r["original_values"][k] for k in r["cells"]}
        rows.append({"cells": cells, "source_row": index})
    for (index, sub), new in changes.get("cells", {}).items():
        rows[index]["cells"][sub] = new
    return rows


def updated(response) -> dict:
    assert response.status_code == 200, response.text
    return response.json()["documents"][0]["values"]["line_items"]


def test_editing_one_cell_keeps_the_other_cells_statuses(client, reviewed):
    rows = as_edit(table(reviewed), cells={(1, "quantity"): "16"})
    items = updated(edit_rows(client, reviewed, rows))

    assert items["edited"] is True
    assert items["value"][1]["values"]["quantity"] == 16
    changed = items["value"][1]["cells"]["quantity"]
    assert (changed["status"], changed["edited"]) == ("unverified", True)
    assert changed["detail"] == "Edited by a reviewer; not checked against the document."
    kept = items["value"][1]["cells"]["description"]
    assert (kept["status"], kept["edited"]) == ("verified", False)
    assert cell_statuses(items)[0] == cell_statuses(table(reviewed))[0]
    assert items["value"][1]["source_text"] == TRUFFLE_LINE
    assert items["value"][1]["original_values"]["quantity"] == "15.00"
    assert items["status"] == "unverified"


def test_an_unchanged_cell_typed_in_another_format_is_kept(client, reviewed):
    rows = as_edit(table(reviewed), cells={(0, "quantity"): "1"})
    items = updated(edit_rows(client, reviewed, rows))

    assert items["value"][0]["cells"]["quantity"]["status"] == "verified"
    assert items["status"] == "verified"


def test_an_invalid_cell_edit_is_stored_as_invalid(client, reviewed):
    rows = as_edit(table(reviewed), cells={(0, "unit_price"): "seventy"})
    items = updated(edit_rows(client, reviewed, rows))

    assert items["value"][0]["cells"]["unit_price"]["status"] == "invalid"
    assert items["status"] == "invalid"


def test_rows_can_be_added_and_deleted(client, reviewed):
    rows = as_edit(table(reviewed))[1:]  # delete the chair
    rows.append({"cells": {"description": "Olive Oil", "quantity": "1", "unit_price": "1.00"}})
    items = updated(edit_rows(client, reviewed, rows))

    assert [r["values"]["description"] for r in items["value"]] == [
        "Luxury Truffles",
        "Olive Oil",
    ]
    assert items["value"][0]["cells"]["description"]["status"] == "verified"
    new = items["value"][1]
    assert {c["status"] for k, c in new["cells"].items() if k != "note"} == {"unverified"}
    assert new["source_text"] is None
    assert items["status"] == "unverified"


def test_deleting_every_row_makes_the_table_missing(client, reviewed):
    items = updated(edit_rows(client, reviewed, []))

    assert items["status"] == "missing"
    assert items["value"] is None


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ("Office Chair", "must be a list of rows"),
        ([{"cells": {"sku": "X"}}], "no sub-field named sku"),
        ([{"cells": {"description": "X"}, "source_row": 5}], "source_row 5 is invalid"),
        (
            [
                {"cells": {"description": "X"}, "source_row": 0},
                {"cells": {"description": "Y"}, "source_row": 0},
            ],
            "source_row 0 is invalid",
        ),
        ([{"description": "X"}], "Each row must be an object"),
    ],
)
def test_malformed_row_edits_are_rejected(client, reviewed, rows, message):
    response = edit_rows(client, reviewed, rows)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_review_changes"
    assert message in response.json()["error"]["details"][0]["message"]
    after = client.get(f"/v1/runs/{reviewed['id']}/results").json()
    assert after["documents"][0]["values"]["line_items"] == table(reviewed)


def test_a_table_edit_can_be_reverted(client, reviewed):
    edit_rows(client, reviewed, [])
    response = client.patch(
        f"/v1/runs/{reviewed['id']}/results",
        json={"edits": [{"document_id": reviewed["doc"], "field": "line_items", "revert": True}]},
    )

    assert updated(response) == table(reviewed)


# --- exports ------------------------------------------------------------------


@pytest.fixture
def confirmed(client, reviewed) -> dict:
    rows = as_edit(table(reviewed), cells={(1, "quantity"): "16"})
    assert edit_rows(client, reviewed, rows).status_code == 200
    assert client.post(f"/v1/runs/{reviewed['id']}/confirm").status_code == 200
    return reviewed


def export(client, r, fmt):
    response = client.get(f"/v1/runs/{r['id']}/export", params={"format": fmt})
    assert response.status_code == 200, response.text
    return response


def unzip(response) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def read_csv(content: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(content.decode())))


def test_json_nests_rows_with_cell_lineage(client, confirmed):
    document = export(client, confirmed, "json").json()["documents"][0]
    items = document["fields"]["line_items"]

    assert items["status"] == "unverified"
    assert items["edited"] is True
    assert [r["row_index"] for r in items["rows"]] == [0, 1]
    truffles = items["rows"][1]
    assert truffles["values"]["quantity"] == 16
    assert truffles["cells"]["quantity"] == {
        "status": "unverified",
        "status_detail": "Edited by a reviewer; not checked against the document.",
        "edited": True,
        "original_value": "15.00",
    }
    assert truffles["source_text"] == TRUFFLE_LINE
    assert "value" not in items


def test_csv_writes_one_file_per_table_linked_by_document_id(client, confirmed):
    files = unzip(export(client, confirmed, "csv"))

    assert sorted(files) == ["lineage.csv", "main.csv", "manifest.json", "tables/line_items.csv"]
    main = read_csv(files["main.csv"])
    assert list(main[0]) == ["document_id", "filename", "invoice_number"]  # no table column
    rows = read_csv(files["tables/line_items.csv"])
    assert list(rows[0]) == [
        "document_id",
        "row_index",
        "description",
        "quantity",
        "unit_price",
        "note",
    ]
    assert [(r["document_id"], r["row_index"]) for r in rows] == [
        (confirmed["doc"], "0"),
        (confirmed["doc"], "1"),
    ]
    assert (rows[1]["description"], rows[1]["quantity"], rows[1]["unit_price"]) == (
        "Luxury Truffles",
        "16",
        "10.00",
    )
    assert rows[0]["note"] == ""


def test_lineage_covers_the_table_and_each_cell(client, confirmed):
    rows = read_csv(unzip(export(client, confirmed, "csv"))["lineage.csv"])

    assert list(rows[0])[:5] == ["document_id", "filename", "field", "row_index", "sub_field"]
    scalar = [r for r in rows if r["field"] == "invoice_number"]
    assert [(r["row_index"], r["sub_field"]) for r in scalar] == [("", "")]
    overall = [r for r in rows if r["field"] == "line_items" and r["sub_field"] == ""]
    assert [(r["status"], r["edited"]) for r in overall] == [("unverified", "true")]
    cells = {
        (r["row_index"], r["sub_field"]): r
        for r in rows
        if r["field"] == "line_items" and r["sub_field"]
    }
    assert len(cells) == 2 * 4
    quantity = cells[("1", "quantity")]
    assert (quantity["status"], quantity["edited"], quantity["original_value"]) == (
        "unverified",
        "true",
        "15.00",
    )
    assert (quantity["page"], quantity["source_text"]) == ("1", TRUFFLE_LINE)
    assert cells[("0", "unit_price")]["status"] == "verified"


def test_parquet_table_file_is_typed(client, confirmed):
    files = unzip(export(client, confirmed, "parquet"))
    assert "tables/line_items.parquet" in files
    items = pq.read_table(io.BytesIO(files["tables/line_items.parquet"]))

    schema = {f.name: f.type for f in items.schema}
    assert schema["row_index"] == pa.int32()
    assert schema["quantity"] == pa.float64()
    assert schema["unit_price"] == pa.decimal128(38, 2)
    assert items.to_pylist()[1]["unit_price"] == Decimal("10.00")
    lineage = pq.read_table(io.BytesIO(files["lineage.parquet"]))
    assert {f.name: f.type for f in lineage.schema}["row_index"] == pa.int32()


def test_the_manifest_describes_table_files(client, confirmed):
    manifest = json.loads(unzip(export(client, confirmed, "csv"))["manifest.json"])

    items = manifest["fields"][1]
    assert items["type"] == "table"
    assert [s["name"] for s in items["sub_fields"]][:2] == ["description", "quantity"]
    assert manifest["files"]["tables"] == {"line_items": "tables/line_items.csv"}


def test_an_excluded_table_is_not_exported(client, reviewed):
    client.patch(
        f"/v1/runs/{reviewed['id']}/results", json={"fields": {"line_items": {"included": False}}}
    )
    client.post(f"/v1/runs/{reviewed['id']}/confirm")

    files = unzip(export(client, reviewed, "csv"))
    assert sorted(files) == ["lineage.csv", "main.csv", "manifest.json"]
    assert b"line_items" not in files["lineage.csv"]
    assert "line_items" not in json.dumps(export(client, reviewed, "json").json()["documents"])
