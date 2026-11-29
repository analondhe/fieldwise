"""Ticket 03: source check and lineage (ADR 0017), against real PDF text layers."""

import pytest
from conftest import FIXTURES, INVOICE_PDF, create_run, wait_for_state

TWO_PAGES = FIXTURES / "qualityhosting_invoice_2_pages.pdf"
SCANNED = FIXTURES / "azure_interior_invoice_scanned.pdf"


def extract(client, fake, pdf, fields: list[dict], output: dict) -> dict:
    """Run fields over a real PDF with the fake returning `output`; return the values."""
    fake.script(pdf.name, output)
    response = create_run(client, fields, files=[(pdf.name, pdf.read_bytes())])
    assert response.status_code == 202, response.text
    run_id = response.json()["id"]
    wait_for_state(client, run_id, "ready_for_review")
    return client.get(f"/v1/runs/{run_id}/results").json()["documents"][0]["values"]


def one(value, page, source_text) -> dict:
    return {"value": value, "page": page, "source_text": source_text}


# --- verified -----------------------------------------------------------------


def test_values_quoted_from_the_document_are_verified(client, fake):
    values = extract(
        client,
        fake,
        INVOICE_PDF,
        [
            {"name": "invoice_number"},
            {"name": "invoice_date", "type": "date"},
            {"name": "total", "type": "money"},
            {"name": "sections", "type": "list_of_text"},
        ],
        {
            "invoice_number": one("INV/2023/03/0008", 1, "Invoice INV/2023/03/0008"),
            "invoice_date": one("03/20/2023", 1, "03/20/2023 04/04/2023 CUSTREF123"),
            "total": one("$ 279.84", 1, "Total $ 279.84"),
            "sections": one(["Non Food", "Food Products"], 1, "--- Non Food ---"),
        },
    )

    assert {name: v["status"] for name, v in values.items()} == dict.fromkeys(values, "verified")
    assert values["invoice_date"]["value"] == "2023-03-20"
    assert values["total"]["page"] == 1
    assert all(v["status_detail"] is None for v in values.values())


def test_matching_ignores_case_whitespace_and_punctuation(client, fake):
    values = extract(
        client,
        fake,
        INVOICE_PDF,
        [{"name": "total", "type": "money"}, {"name": "terms"}],
        {
            "total": one("$279.84", 1, "TOTAL:  $279.84"),
            "terms": one("15 days", 1, "payment terms 15 days"),
        },
    )

    assert values["total"]["status"] == "verified"
    assert values["terms"]["status"] == "verified"


# --- unverified ---------------------------------------------------------------


def test_fabricated_source_text_is_unverified(client, fake):
    values = extract(
        client,
        fake,
        INVOICE_PDF,
        [{"name": "total", "type": "money"}],
        {"total": one("$ 1,279.84", 1, "Grand Total $ 1,279.84")},
    )

    assert values["total"]["status"] == "unverified"
    assert values["total"]["value"] == "1279.84"
    assert values["total"]["status_detail"] == "The source text was not found in the document."


def test_a_value_that_is_not_in_its_real_source_text_is_unverified(client, fake):
    # Real quote, wrong value: the confident-wrong case the value check exists for.
    values = extract(
        client,
        fake,
        INVOICE_PDF,
        [{"name": "total", "type": "money"}],
        {"total": one("$ 999.00", 1, "Total $ 279.84")},
    )

    assert values["total"]["status"] == "unverified"
    assert "does not appear in its source text" in values["total"]["status_detail"]


def test_a_list_item_not_in_the_document_is_unverified(client, fake):
    values = extract(
        client,
        fake,
        INVOICE_PDF,
        [{"name": "products", "type": "list_of_text"}],
        {"products": one(["Office Chair", "Standing Desk"], 1, "[FURN_7777] Office Chair")},
    )

    assert values["products"]["status"] == "unverified"
    assert values["products"]["status_detail"] == (
        "The item “Standing Desk” was not found in the document."
    )


def test_no_source_text_is_unverified(client, fake):
    values = extract(
        client,
        fake,
        INVOICE_PDF,
        [{"name": "total", "type": "money"}],
        {"total": one("$ 279.84", 1, None)},
    )

    assert values["total"]["status"] == "unverified"
    assert "No source text" in values["total"]["status_detail"]


def test_values_from_a_scanned_page_are_unverified(client, fake):
    values = extract(
        client,
        fake,
        SCANNED,
        [{"name": "total", "type": "money"}],
        {"total": one("$ 279.84", 1, "Total $ 279.84")},
    )

    assert values["total"]["status"] == "unverified"
    assert values["total"]["value"] == "279.84"
    assert "no text layer (scanned)" in values["total"]["status_detail"]


# --- wrong page ---------------------------------------------------------------


def test_text_on_another_page_is_verified_and_the_page_is_corrected(client, fake):
    # "Total EUR 34,73" is only on page 2; the model claims page 1.
    values = extract(
        client,
        fake,
        TWO_PAGES,
        [{"name": "total", "type": "money"}],
        {"total": one("EUR 34,73", 1, "Total EUR 34,73")},
    )

    total = values["total"]
    assert total["status"] == "verified"
    assert total["value"] == "34.73"
    assert (total["page"], total["original_page"]) == (2, 1)
    assert total["status_detail"] == "Found on page 2; the model reported page 1."


def test_the_reported_page_wins_when_the_text_is_on_several_pages(client, fake):
    # The invoice number header repeats on both pages.
    values = extract(
        client,
        fake,
        TWO_PAGES,
        [{"name": "invoice_number"}],
        {"invoice_number": one("30064443", 2, "Rechnungsnr. 30064443")},
    )

    assert values["invoice_number"]["status"] == "verified"
    assert values["invoice_number"]["page"] == 2
    assert values["invoice_number"]["status_detail"] is None


@pytest.mark.parametrize("reported", [None, 7])
def test_a_missing_or_impossible_page_is_replaced_by_where_the_text_is(client, fake, reported):
    values = extract(
        client,
        fake,
        TWO_PAGES,
        [{"name": "terms"}],
        {"terms": one("14 Tage netto", reported, "Zahlungsbedingungen 14 Tage netto")},
    )

    assert values["terms"]["status"] == "verified"
    assert values["terms"]["page"] == 2
    assert values["terms"]["original_page"] == reported


# --- precedence ---------------------------------------------------------------


def test_status_precedence_missing_invalid_unverified_verified(client, fake):
    values = extract(
        client,
        fake,
        INVOICE_PDF,
        [
            {"name": "missing_field", "type": "money", "required": True},
            {"name": "invalid_field", "type": "date"},
            {"name": "unverified_field", "type": "money"},
            {"name": "verified_field", "type": "money"},
        ],
        {
            # A source quote doesn't rescue a missing value...
            "missing_field": one(None, 1, "Total $ 279.84"),
            # ...nor an invalid one, even when the quote is real.
            "invalid_field": one("03/04/2023", 1, "Total $ 279.84"),
            "unverified_field": one("$ 280.00", 1, "Total $ 280.00"),
            "verified_field": one("$ 279.84", 1, "Total $ 279.84"),
        },
    )

    assert [v["status"] for v in values.values()] == [
        "missing",
        "invalid",
        "unverified",
        "verified",
    ]


def test_lineage_keeps_what_the_model_returned(client, fake):
    values = extract(
        client,
        fake,
        TWO_PAGES,
        [{"name": "total", "type": "money"}],
        {"total": one("EUR 34,73", 1, "Total EUR 34,73")},
    )

    total = values["total"]
    assert total["original_value"] == "EUR 34,73"
    assert total["original_page"] == 1
    assert total["source_text"] == "Total EUR 34,73"
