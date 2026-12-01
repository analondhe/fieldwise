"""Ticket 10: the eval harness scores a golden set run through the real pipeline (ADR 0024).

The fake model client stands in for the model; everything else (API, checks, retry) is
real, so these tests pin down the scoring rules and the report's numbers.
"""

import json
from pathlib import Path

import pytest
from conftest import INVOICE_PDF

from fieldwise.config import Settings
from fieldwise.evals.cli import main
from fieldwise.evals.golden import GoldenError, load_golden
from fieldwise.evals.report import render, render_comparison
from fieldwise.evals.runner import run_eval
from fieldwise.model_client import ModelClientError
from fieldwise.model_client.fake import FakeModelClient

GOLDEN = f"""
documents:
  - id: invoice
    file: {INVOICE_PDF}
    kind: invoice
    source: test
    license: MIT
    fields:
      - {{name: invoice_number, type: text}}
      - {{name: vendor, type: text}}
      - {{name: invoice_date, type: date}}
      - {{name: total, type: money}}
      - {{name: po_number, type: text}}
      - name: line_items
        type: table
        sub_fields:
          - {{name: description, type: text}}
          - {{name: amount, type: money}}
    expected:
      invoice_number: INV/2023/03/0008
      vendor: Azure Interior
      invoice_date: 2023-03-20
      total: "279.84"
      po_number: null
      line_items:
        - {{description: Office Chair, amount: "70.00"}}
        - {{description: Luxury Truffles, amount: "150.00"}}
"""


def value(v, source, page=1):
    return {"value": v, "page": page, "source_text": source}


def row(description, amount, source):
    return {
        "cells": {"description": description, "amount": amount},
        "page": 1,
        "source_text": source,
    }


ANSWER = {
    "invoice_number": value("INV/2023/03/0008", "Invoice INV/2023/03/0008"),  # right
    "vendor": value("Azure Interiors", "Azure Interior"),  # fuzzy only, unverified
    "invoice_date": value("03/20/2023", "03/20/2023 04/04/2023"),  # right
    "total": value("$ 262.90", "Subtotal $ 262.90"),  # wrong but verified: confident-wrong
    "po_number": value(None, None),  # correctly absent
    "line_items": {
        "rows": [
            row("Office Chair", "70.00", "[FURN_7777] Office Chair 1.00 Units 70.00"),
            # the second row is missing: its two cells are wrong (and caught: missing)
        ]
    },
}


@pytest.fixture
def golden(tmp_path: Path) -> Path:
    path = tmp_path / "golden.yaml"
    path.write_text(GOLDEN)
    return path


def evaluate(golden: Path, tmp_path: Path, fake: FakeModelClient) -> dict:
    return run_eval(load_golden(golden), Settings(data_dir=tmp_path), model_client=fake)


def test_the_harness_scores_strict_fuzzy_caught_and_confident_wrong(golden, tmp_path):
    fake = FakeModelClient()
    fake.script(INVOICE_PDF.name, ANSWER)

    result = evaluate(golden, tmp_path, fake)
    s = result["summary"]
    [doc] = result["documents"]
    by_field = {(v["field"], v["row"]): v for v in doc["values"]}

    # 5 scalar fields + 4 table cells (2 expected rows x 2 sub-fields)
    assert s["values"] == 9
    assert by_field[("vendor", None)]["strict"] is False
    assert by_field[("vendor", None)]["fuzzy"] is True
    assert by_field[("po_number", None)]["fuzzy"] is True  # absent and returned as missing
    assert by_field[("line_items.description", 0)]["strict"] is True
    assert by_field[("line_items.amount", 0)]["fuzzy"] is True
    assert by_field[("line_items.amount", 1)]["status"] == "missing"

    assert s["accuracy_strict"] == pytest.approx(5 / 9, abs=1e-4)
    assert s["accuracy_fuzzy"] == pytest.approx(6 / 9, abs=1e-4)
    assert s["wrong"] == 3  # total, and both cells of the missing row
    assert s["confident_wrong"] == 1
    assert by_field[("total", None)]["status"] == "verified"
    assert s["caught"] == 2
    assert s["catch_rate"] == pytest.approx(2 / 3, abs=1e-4)
    assert s["cost_usd"] == pytest.approx(0.006)  # the retry call counts too
    assert s["worst_fields"][0]["field"] == "invoice: total"  # confident-wrong first


def test_a_failed_document_scores_every_value_as_wrong_but_caught(golden, tmp_path):
    fake = FakeModelClient()
    fake.script(INVOICE_PDF.name, ModelClientError("The model API is down."))

    result = evaluate(golden, tmp_path, fake)
    s = result["summary"]

    assert result["documents"][0]["state"] == "failed"
    assert s["failed_documents"] == 1
    assert s["confident_wrong"] == 0
    assert s["wrong"] == s["caught"] == 8  # every expected value except the absent one
    assert {v["status"] for v in result["documents"][0]["values"]} == {"failed"}


def test_report_and_comparison_render_the_numbers(golden, tmp_path):
    fake = FakeModelClient()
    fake.script(INVOICE_PDF.name, ANSWER)
    result = evaluate(golden, tmp_path, fake)

    report = render(result)
    comparison = render_comparison([result, result])

    assert "| **Confident-wrong** (wrong but `verified`) | **1** |" in report
    assert "| invoice | total | 279.84 | 262.90 | verified |" in report
    assert "| Accuracy, fuzzy | 66.7% | 66.7% |" in comparison


def test_golden_values_must_cover_exactly_the_defined_fields(tmp_path):
    path = tmp_path / "golden.yaml"
    path.write_text(GOLDEN.replace("      po_number: null\n", ""))

    with pytest.raises(GoldenError, match="missing: \\['po_number'\\]"):
        load_golden(path)


def test_the_compare_command_prints_a_table(golden, tmp_path, capsys):
    fake = FakeModelClient()
    fake.script(INVOICE_PDF.name, ANSWER)
    result_file = tmp_path / "result.json"
    result_file.write_text(json.dumps(evaluate(golden, tmp_path, fake)))

    main(["compare", str(result_file)])

    assert "| Confident-wrong | 1 |" in capsys.readouterr().out


def test_the_real_golden_set_is_well_formed():
    documents = load_golden(Path(__file__).parents[2] / "evals" / "golden.yaml")

    assert len(documents) == 10
    assert sum(any(f.type == "table" for f in d.fields) for d in documents) >= 1
    assert all(d.source and d.license for d in documents)
