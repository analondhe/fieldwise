"""Ticket 02: field types, normalization, constraints, and missing/invalid statuses.

The fake model returns values as printed in the document (ADR 0016); the API must
normalize them and assign statuses in code.
"""

import pytest
from conftest import INVOICE_PDF, create_run, wait_for_state

ALL_TYPES = ["text", "number", "money", "date", "boolean", "list_of_text"]


def extract(client, fake, field: dict, raw_value) -> dict:
    """Run one field through the API with the fake returning `raw_value`; return its result."""
    field = {"name": "f", **field}
    fake.script(
        INVOICE_PDF.name,
        {field["name"]: {"value": raw_value, "page": 1, "source_text": "source"}},
    )
    response = create_run(client, [field])
    assert response.status_code == 202, response.text
    run_id = response.json()["id"]
    wait_for_state(client, run_id, "ready_for_review")
    document = client.get(f"/v1/runs/{run_id}/results").json()["documents"][0]
    return document["values"][field["name"]]


# --- normalization ------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("279.84", "279.84"),
        ("$ 279.84", "279.84"),
        ("$1,234.56", "1234.56"),
        ("1.234,56 €", "1234.56"),
        ("EUR 1.234.567,89", "1234567.89"),
        ("USD 12", "12"),
        ("1 234,50", "1234.50"),
        ("1'234.50", "1234.50"),
        ("12,5", "12.5"),
        ("0.250", "0.250"),
        ("(42.00)", "-42.00"),
        ("-$5.00", "-5.00"),
        ("$-5.00", "-5.00"),
        ("₹1,23,456.00", "123456.00"),
        ("£ 10", "10"),
    ],
)
def test_money_is_normalized_to_a_decimal_string(client, fake, raw, expected):
    result = extract(client, fake, {"type": "money"}, raw)

    assert result["status"] == "unverified"
    assert result["value"] == expected
    assert result["original_value"] == raw


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("42", 42),
        ("1,000,000", 1000000),
        ("3.5", 3.5),
        ("-7", -7),
        ("15.00%", 15),
        ("2.5 %", 2.5),
        ("1.000.000", 1000000),
    ],
)
def test_numbers_are_normalized(client, fake, raw, expected):
    result = extract(client, fake, {"type": "number"}, raw)

    assert result["status"] == "unverified"
    assert result["value"] == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2023-03-20", "2023-03-20"),
        ("2023/3/20", "2023-03-20"),
        ("03/20/2023", "2023-03-20"),
        ("20/03/2023", "2023-03-20"),
        ("20.03.2023", "2023-03-20"),
        ("04/04/2023", "2023-04-04"),
        ("03/20/23", "2023-03-20"),
        ("20 Mar 2023", "2023-03-20"),
        ("20-Mar-2023", "2023-03-20"),
        ("March 20, 2023", "2023-03-20"),
        ("Mar. 20 2023", "2023-03-20"),
        ("20th March 2023", "2023-03-20"),
        ("the 20th of March, 2023", "2023-03-20"),
        ("Monday, March 20, 2023", "2023-03-20"),
        ("2023-03-20T10:15:00Z", "2023-03-20"),
        ("1 Sept 85", "1985-09-01"),
    ],
)
def test_dates_are_normalized_to_iso_8601(client, fake, raw, expected):
    result = extract(client, fake, {"type": "date"}, raw)

    assert result["status"] == "unverified"
    assert result["value"] == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Yes", True),
        ("no", False),
        ("TRUE", True),
        ("false", False),
        ("Y", True),
        ("X", True),
        ("☑", True),
        ("☐", False),
        ("Checked", True),
        ("unchecked", False),
    ],
)
def test_booleans_are_normalized(client, fake, raw, expected):
    result = extract(client, fake, {"type": "boolean"}, raw)

    assert result["status"] == "unverified"
    assert result["value"] is expected


def test_text_whitespace_is_collapsed(client, fake):
    result = extract(client, fake, {"type": "text"}, "  Azure \n Interior  ")

    assert result["value"] == "Azure Interior"
    assert result["original_value"] == "  Azure \n Interior  "


def test_list_of_text_is_trimmed_and_blank_items_dropped(client, fake):
    result = extract(
        client, fake, {"type": "list_of_text"}, [" Beeswax XL ", "", "Office  Chair", "  "]
    )

    assert result["status"] == "unverified"
    assert result["value"] == ["Beeswax XL", "Office Chair"]


def test_list_of_text_accepts_a_single_string(client, fake):
    result = extract(client, fake, {"type": "list_of_text"}, "Olive Oil")

    assert result["value"] == ["Olive Oil"]


# --- invalid values -----------------------------------------------------------


@pytest.mark.parametrize(
    ("field_type", "raw", "reason"),
    [
        ("money", "1,234", "ambiguous"),
        ("money", "1.234", "ambiguous"),
        ("money", "about fifty dollars", "not an amount"),
        ("money", "1,23,4.00", "misplaced separators"),
        ("money", "15%", "not an amount"),
        ("number", "12 kg", "not a number"),
        ("number", "$5", "not a number"),
        ("date", "03/04/2023", "ambiguous"),
        ("date", "02/30/2023", "not a real calendar date"),
        ("date", "next Tuesday", "not a date"),
        ("date", "Smarch 3 2023", "not a date"),
        ("boolean", "maybe", "not a yes/no value"),
        ("text", ["a", "b"], "Expected a single value"),
        ("date", ["2023-03-20"], "Expected a single value"),
    ],
)
def test_values_that_fail_the_type_check_are_invalid(client, fake, field_type, raw, reason):
    result = extract(client, fake, {"type": field_type}, raw)

    assert result["status"] == "invalid"
    assert result["value"] is None
    assert reason in result["status_detail"]
    assert result["original_value"] == raw


# --- constraints --------------------------------------------------------------


def test_pattern_must_fully_match(client, fake):
    field = {"type": "text", "pattern": r"INV/\d{4}/\d{2}/\d{4}"}

    ok = extract(client, fake, field, "INV/2023/03/0008")
    bad = extract(client, fake, field, "INV/2023/03/0008-A")

    assert ok["status"] == "unverified"
    assert bad["status"] == "invalid"
    assert bad["value"] == "INV/2023/03/0008-A"
    assert "does not match the pattern" in bad["status_detail"]


def test_allowed_values_match_ignoring_case_and_return_the_canonical_spelling(client, fake):
    field = {"type": "text", "allowed_values": ["Net 15", "Net 30"]}

    ok = extract(client, fake, field, "NET  15")
    bad = extract(client, fake, field, "Net 60")

    assert (ok["status"], ok["value"]) == ("unverified", "Net 15")
    assert bad["status"] == "invalid"
    assert "not one of the allowed values" in bad["status_detail"]


def test_list_constraints_apply_to_each_item(client, fake):
    field = {"type": "list_of_text", "allowed_values": ["Food", "Non Food"]}

    ok = extract(client, fake, field, ["food", "NON FOOD"])
    bad = extract(client, fake, field, ["Food", "Toys"])

    assert (ok["status"], ok["value"]) == ("unverified", ["Food", "Non Food"])
    assert bad["status"] == "invalid"
    assert "“Toys”" in bad["status_detail"]


# --- missing ------------------------------------------------------------------


@pytest.mark.parametrize("field_type", ALL_TYPES)
@pytest.mark.parametrize("raw", [None, "", "   ", []])
def test_no_value_is_missing_for_every_type(client, fake, field_type, raw):
    result = extract(client, fake, {"type": field_type}, raw)

    assert result["status"] == "missing"
    assert result["value"] is None
    assert result["status_detail"] is None


def test_required_fields_with_no_value_are_missing_with_a_reason(client, fake):
    result = extract(client, fake, {"type": "date", "required": True}, None)

    assert result["status"] == "missing"
    assert result["status_detail"] == "Required field not found in the document."


def test_missing_takes_precedence_over_invalid(client, fake):
    result = extract(client, fake, {"type": "text", "pattern": "[0-9]+"}, "")

    assert result["status"] == "missing"


# --- runtime schema -----------------------------------------------------------


def test_the_runtime_schema_asks_for_values_as_printed(client, fake):
    fields = [{"name": f"field_{t}", "type": t, "description": t} for t in ALL_TYPES]
    fake.script(INVOICE_PDF.name, {})

    run_id = create_run(client, fields).json()["id"]
    wait_for_state(client, run_id, "ready_for_review")

    properties = fake.calls[0].json_schema["properties"]
    assert list(properties) == [f["name"] for f in fields]
    for t in ALL_TYPES:
        value_schema = properties[f"field_{t}"]["properties"]["value"]
        if t == "list_of_text":
            assert value_schema == {"type": ["array", "null"], "items": {"type": "string"}}
        else:
            assert value_schema == {"type": ["string", "null"]}


# --- field definitions --------------------------------------------------------


def test_every_scalar_type_and_constraint_is_accepted_and_returned(client, fake):
    fields = [
        {"name": "invoice_number", "type": "text", "required": True, "pattern": r"INV/.+"},
        {"name": "quantity", "type": "number"},
        {"name": "total", "type": "money", "description": "Grand total"},
        {"name": "due_date", "type": "date"},
        {"name": "paid", "type": "boolean"},
        {"name": "sections", "type": "list_of_text", "allowed_values": ["Food", "Non Food"]},
    ]
    fake.script(INVOICE_PDF.name, {})

    run = create_run(client, fields).json()

    assert [(f["name"], f["type"]) for f in run["fields"]] == [
        (f["name"], f["type"]) for f in fields
    ]
    assert run["fields"][0]["required"] is True
    assert run["fields"][0]["pattern"] == "INV/.+"
    assert run["fields"][5]["allowed_values"] == ["Food", "Non Food"]


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ({"type": "text", "pattern": "INV/("}, "not a valid regular expression"),
        ({"type": "money", "pattern": r"\d+"}, "only to text and list_of_text"),
        ({"type": "date", "allowed_values": ["2023"]}, "only to text and list_of_text"),
        ({"type": "text", "allowed_values": []}, "non-empty list"),
        ({"type": "text", "allowed_values": ["A", " "]}, "non-empty strings"),
        ({"type": "text", "allowed_values": ["Net 15", "net 15"]}, "unique"),
        ({"type": "table"}, "at least one sub-field"),
    ],
)
def test_invalid_constraints_are_rejected_with_a_reason(client, field, message):
    response = create_run(client, [{"name": "ok"}, {"name": "f", **field}])

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_field_definitions"
    [detail] = error["details"]
    assert detail["index"] == 1
    assert message in detail["message"]
