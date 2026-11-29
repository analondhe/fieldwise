"""Ticket 04: one retry per document for fields that aren't verified, told why (ADR 0019)."""

from conftest import INVOICE_PDF, create_run, wait_for_state

from fieldwise.model_client import ModelClientError

FIELDS = [
    {"name": "invoice_number"},
    {"name": "invoice_date", "type": "date"},
    {"name": "total", "type": "money"},
]

GOOD = {
    "invoice_number": {
        "value": "INV/2023/03/0008",
        "page": 1,
        "source_text": "Invoice INV/2023/03/0008",
    },
    "invoice_date": {"value": "03/20/2023", "page": 1, "source_text": "03/20/2023 04/04/2023"},
    "total": {"value": "$ 279.84", "page": 1, "source_text": "Total $ 279.84"},
}
# The live Qwen run's mistake: label and value joined across text-layer lines.
SPLIT_QUOTE = {"value": "03/20/2023", "page": 1, "source_text": "Invoice Date: 03/20/2023"}


def run(client, fake, *responses, fields=FIELDS) -> dict:
    fake.script(INVOICE_PDF.name, *responses)
    run_id = create_run(client, fields).json()["id"]
    wait_for_state(client, run_id, "ready_for_review")
    return client.get(f"/v1/runs/{run_id}/results").json()["documents"][0]


def test_no_retry_when_everything_is_verified(client, fake):
    document = run(client, fake, GOOD)

    assert len(fake.calls) == 1
    assert {v["status"] for v in document["values"].values()} == {"verified"}
    assert not any(v["retried"] for v in document["values"].values())


def test_the_retry_fixes_a_field(client, fake):
    first = {**GOOD, "invoice_date": SPLIT_QUOTE}
    retry = {"invoice_date": GOOD["invoice_date"]}

    document = run(client, fake, first, retry)

    assert len(fake.calls) == 2
    date = document["values"]["invoice_date"]
    assert (date["status"], date["value"], date["retried"]) == ("verified", "2023-03-20", True)
    assert date["source_text"] == "03/20/2023 04/04/2023"
    assert document["values"]["total"]["retried"] is False


def test_the_retry_asks_only_for_the_failing_fields_and_says_why(client, fake):
    first = {
        "invoice_number": GOOD["invoice_number"],
        "invoice_date": SPLIT_QUOTE,  # unverified
        "total": {"value": "about 280", "page": 1, "source_text": "Total $ 279.84"},  # invalid
        # vendor missing
    }
    fields = [*FIELDS, {"name": "vendor_name"}]

    run(client, fake, first, {}, fields=fields)

    initial, retry = fake.calls
    assert initial.hints is None
    assert retry.field_names == ["invoice_date", "total", "vendor_name"]
    assert list(retry.json_schema["properties"]) == ["invoice_date", "total", "vendor_name"]
    assert retry.hints["invoice_date"].startswith("The source text was not found in the document.")
    assert "'Invoice Date: 03/20/2023'" in retry.hints["invoice_date"]
    assert "one single line" in retry.hints["invoice_date"]
    assert retry.hints["total"].startswith("“about 280” is not an amount of money.")
    assert "exactly as it is printed" in retry.hints["total"]
    assert retry.hints["vendor_name"].startswith("No value was found.")


def test_a_retry_that_does_not_fix_the_field_keeps_the_original(client, fake):
    first = {**GOOD, "invoice_date": SPLIT_QUOTE}
    retry = {"invoice_date": {"value": "20.03.2023", "page": 1, "source_text": "Date 20.03.2023"}}

    document = run(client, fake, first, retry)

    date = document["values"]["invoice_date"]
    assert date["status"] == "unverified"
    assert date["retried"] is True
    assert date["source_text"] == "Invoice Date: 03/20/2023"  # the original, not the retry
    assert date["original_value"] == "03/20/2023"


def test_a_worse_retry_answer_never_replaces_a_better_one(client, fake):
    first = {**GOOD, "invoice_date": SPLIT_QUOTE}  # unverified
    retry = {"invoice_date": {"value": "03/04/2023", "page": 1, "source_text": "x"}}  # invalid

    document = run(client, fake, first, retry)

    date = document["values"]["invoice_date"]
    assert (date["status"], date["value"]) == ("unverified", "2023-03-20")


def test_a_missing_field_found_on_retry_is_filled_in(client, fake):
    first = {k: v for k, v in GOOD.items() if k != "total"}

    document = run(client, fake, first, {"total": GOOD["total"]})

    total = document["values"]["total"]
    assert (total["status"], total["value"], total["retried"]) == ("verified", "279.84", True)


def test_unrequested_keys_in_the_retry_answer_are_ignored(client, fake):
    first = {**GOOD, "invoice_date": SPLIT_QUOTE}
    retry = {
        "invoice_date": GOOD["invoice_date"],
        # Not asked for in the retry: must not overwrite the verified first answer...
        "invoice_number": {"value": "FAKE-1", "page": 1, "source_text": "FAKE-1"},
        # ...and never defined at all.
        "bank_account": {"value": "US1234567890", "page": 1, "source_text": "US1234567890"},
    }

    document = run(client, fake, first, retry)

    assert document["values"]["invoice_number"]["value"] == "INV/2023/03/0008"
    assert document["values"]["invoice_number"]["retried"] is False
    assert "bank_account" not in document["values"]


def test_if_the_retry_call_fails_the_first_results_stand(client, fake):
    first = {**GOOD, "invoice_date": SPLIT_QUOTE}

    document = run(client, fake, first, ModelClientError("OpenRouter error (500): boom"))

    assert len(fake.calls) == 2
    assert document["state"] == "done"
    assert document["error"] is None
    assert document["values"]["invoice_date"]["status"] == "unverified"
    assert not any(v["retried"] for v in document["values"].values())


def test_a_failed_first_call_is_not_retried(client, fake):
    document = run(client, fake, ModelClientError("Model API error (529): overloaded"))

    assert len(fake.calls) == 1
    assert document["state"] == "failed"
