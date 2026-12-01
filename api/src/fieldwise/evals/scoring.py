"""Compare extracted values with golden values (ADR 0024).

Every scored item is one scalar value: a field, or one cell of a table field (rows are
compared in order). Money, numbers, dates, and booleans must match exactly after
normalization. Text is scored twice: strict (identical apart from whitespace) and fuzzy
(at least 90% similar, ignoring case). A value counts as **wrong** when it fails even the
fuzzy comparison; a wrong value that is `verified` is **confident-wrong**.
"""

import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from typing import Any

from fieldwise.fields import FieldDefinition, FieldType

FUZZY_THRESHOLD = 0.9


@dataclass(frozen=True)
class Scored:
    field: str  # "total", or "line_items.amount" for a table cell
    row: int | None  # table row index (0-based); None for a field
    expected: Any
    got: Any
    status: str  # the value's status; "failed" when the document failed
    strict: bool
    fuzzy: bool

    @property
    def wrong(self) -> bool:
        return not self.fuzzy

    @property
    def confident_wrong(self) -> bool:
        return self.wrong and self.status == "verified"

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def score_document(
    fields: list[FieldDefinition],
    expected: dict[str, Any],
    values: dict[str, Any] | None,
) -> list[Scored]:
    """Score one document. `values` is the results view's `values` (None if it failed)."""
    scored: list[Scored] = []
    for f in fields:
        result = (values or {}).get(f.name)
        status = result["status"] if result else "failed"
        got = result["value"] if result else None
        if f.type is FieldType.TABLE:
            scored += _score_table(f, expected[f.name] or [], got or [], values is None)
        else:
            strict, fuzzy = compare(f.type, expected[f.name], got)
            scored.append(Scored(f.name, None, expected[f.name], got, status, strict, fuzzy))
    return scored


def _score_table(
    field: FieldDefinition, expected_rows: list[dict], got_rows: list[dict], failed: bool
) -> list[Scored]:
    """Cell by cell, rows in order. Missing rows score their cells as missing; extra rows
    score their non-blank cells as wrong."""
    scored = []
    for i in range(max(len(expected_rows), len(got_rows))):
        want = expected_rows[i] if i < len(expected_rows) else {}
        row = got_rows[i] if i < len(got_rows) else None
        for sub in field.sub_fields or []:
            expected = want.get(sub.name)
            got = row["values"].get(sub.name) if row else None
            if expected is None and got is None:
                continue  # blank on both sides: nothing to score
            if failed:
                status = "failed"
            elif row is None:
                status = "missing"
            else:
                status = row["cells"].get(sub.name, {}).get("status", "missing")
            strict, fuzzy = compare(sub.type, expected, got)
            scored.append(
                Scored(f"{field.name}.{sub.name}", i, expected, got, status, strict, fuzzy)
            )
    return scored


def compare(field_type: FieldType, expected: Any, got: Any) -> tuple[bool, bool]:
    """(strict, fuzzy) correctness of one value."""
    if expected is None or got is None:
        same = expected is None and got is None
        return same, same
    match field_type:
        case FieldType.TEXT:
            return _text_strict(expected, got), _text_fuzzy(expected, got)
        case FieldType.LIST_OF_TEXT:
            return _list_match(expected, got, _text_strict), _list_match(expected, got, _text_fuzzy)
        case FieldType.NUMBER | FieldType.MONEY:
            same = _decimal(expected) is not None and _decimal(expected) == _decimal(got)
        case _:  # date (ISO strings) and boolean
            same = expected == got
    return same, same


def _squash(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def _text_strict(expected: Any, got: Any) -> bool:
    return _squash(expected) == _squash(got)


def similarity(expected: Any, got: Any) -> float:
    a, b = _squash(expected).casefold(), _squash(got).casefold()
    return SequenceMatcher(None, a, b).ratio()


def _text_fuzzy(expected: Any, got: Any) -> bool:
    return similarity(expected, got) >= FUZZY_THRESHOLD


def _list_match(expected: list, got: list, same) -> bool:
    """Same items in any order, each matched once."""
    if not isinstance(got, list) or len(expected) != len(got):
        return False
    remaining = list(got)
    for item in expected:
        match = next((g for g in remaining if same(item, g)), None)
        if match is None:
            return False
        remaining.remove(match)
    return True


def _decimal(value: Any) -> Decimal | None:
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None
