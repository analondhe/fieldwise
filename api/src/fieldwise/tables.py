"""Table fields (ADR 0022): per-cell checks, the table's overall status, and row edits.

A checked table value is a list of rows:

    {"values": {sub: normalized}, "cells": {sub: {"status", "detail", "edited"}},
     "original_values": {sub: as printed by the model}, "page", "original_page",
     "source_text"}

Each cell is checked like a scalar field against its row's source text, so a cell is
verified only if its value appears in the row's quoted line. The table's status is the
worst of its cells, ignoring blank cells of optional sub-fields; a table with no rows is
missing.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fieldwise.checks import CheckResult, Status, TextLayer, _is_empty, check_value, type_check
from fieldwise.fields import FieldDefinition

# Higher is better.
RANK = {Status.MISSING: 0, Status.INVALID: 1, Status.UNVERIFIED: 2, Status.VERIFIED: 3}
EDITED_DETAIL = "Edited by a reviewer; not checked against the document."
MAX_ROWS = 1000


class TableEditError(ValueError):
    """A table edit that isn't a list of rows for this table's sub-fields."""


def _subs(field: FieldDefinition) -> list[FieldDefinition]:
    assert field.sub_fields, "table fields always have sub-fields"
    return field.sub_fields


def check_table(field: FieldDefinition, raw_rows: Any, layer: TextLayer) -> CheckResult:
    """Check every cell of the rows the model returned, then summarize."""
    rows: list[dict[str, Any]] = []
    for raw in raw_rows if isinstance(raw_rows, list) else []:
        if not isinstance(raw, dict):
            continue
        printed = raw.get("cells") if isinstance(raw.get("cells"), dict) else {}
        if all(_is_empty(printed.get(s.name)) for s in _subs(field)):
            continue  # a blank row carries nothing to check or export
        page, source_text = raw.get("page"), raw.get("source_text")
        values: dict[str, Any] = {}
        cells: dict[str, dict[str, Any]] = {}
        found_page = None
        for sub in _subs(field):
            result = check_value(sub, printed.get(sub.name), page, source_text, layer)
            values[sub.name] = result.value
            cells[sub.name] = _cell(result)
            if result.status is Status.VERIFIED and found_page is None:
                found_page = result.page
        rows.append(
            {
                "values": values,
                "cells": cells,
                "original_values": {s.name: printed.get(s.name) for s in _subs(field)},
                "page": found_page if found_page is not None else page,
                "original_page": page,
                "source_text": source_text,
            }
        )
    return summarize(field, rows)


def summarize(field: FieldDefinition, rows: list[dict[str, Any]]) -> CheckResult:
    """The table's status: the worst counted cell. Blank optional cells don't count."""
    if not rows:
        detail = "Required field not found in the document." if field.required else None
        return CheckResult(Status.MISSING, None, detail)

    counted: list[tuple[int, str, Status, str | None]] = []
    for index, row in enumerate(rows):
        for sub in _subs(field):
            cell = row["cells"][sub.name]
            status = Status(cell["status"])
            if status is Status.MISSING and not sub.required:
                continue
            counted.append((index, sub.name, status, cell.get("detail")))
    plural = "s" if len(rows) != 1 else ""
    if not counted:  # unreachable: blank rows are dropped, so each row has a counted cell
        return CheckResult(Status.MISSING, rows, f"{len(rows)} row{plural} with no values.")

    worst = min((c[2] for c in counted), key=RANK.__getitem__)
    if worst is Status.VERIFIED:
        return CheckResult(Status.VERIFIED, rows, f"{len(rows)} row{plural}; every cell verified.")
    flagged = [c for c in counted if c[2] is worst]
    index, sub_name, _, detail = flagged[0]
    summary = f"Row {index + 1}, {sub_name}: {detail or worst.value}"
    if len(flagged) > 1:
        more = len(flagged) - 1
        summary += f" ({more} more {worst.value} cell{'s' if more > 1 else ''}.)"
    return CheckResult(worst, rows, summary)


def verified_cells(result: CheckResult) -> int:
    """How many cells are verified: breaks ties between a table and its retry."""
    if not isinstance(result.value, list):
        return 0
    return sum(
        1
        for row in result.value
        for cell in row["cells"].values()
        if cell["status"] == Status.VERIFIED.value
    )


def _cell(result: CheckResult, edited: bool = False) -> dict[str, Any]:
    return {"status": result.status.value, "detail": result.detail, "edited": edited}


# --- review edits -------------------------------------------------------------


class RowEdit(BaseModel):
    """One row of a table edit: the cells as typed, and which current row it came from."""

    model_config = ConfigDict(extra="forbid")

    cells: dict[str, Any] = Field(default_factory=dict)
    source_row: int | None = None  # 0-based index into the current rows; None for a new row


def check_table_edit(field: FieldDefinition, edit: Any, current: Any) -> CheckResult:
    """Re-check an edited table (ADR 0022).

    `edit` is the full new list of rows. A cell whose value is unchanged from its source
    row keeps that cell's status and lineage; every other cell is type-checked and, if
    valid, becomes `unverified` and edited. Raises TableEditError for a malformed edit.
    """
    if edit is None:
        edit = []
    if not isinstance(edit, list):
        raise TableEditError("A table edit must be a list of rows.")
    if len(edit) > MAX_ROWS:
        raise TableEditError(f"A table can have at most {MAX_ROWS} rows.")
    try:
        rows_in = [RowEdit.model_validate(r) for r in edit]
    except ValidationError as exc:
        raise TableEditError(
            "Each row must be an object with `cells` and an optional `source_row`: "
            + exc.errors()[0]["msg"]
        ) from None

    subs = {s.name: s for s in _subs(field)}
    current_rows: list[dict[str, Any]] = current if isinstance(current, list) else []
    used: set[int] = set()
    rows: list[dict[str, Any]] = []
    for number, row_in in enumerate(rows_in, start=1):
        unknown = sorted(set(row_in.cells) - set(subs))
        if unknown:
            raise TableEditError(f"Row {number}: no sub-field named {', '.join(unknown)}.")
        source = None
        if row_in.source_row is not None:
            if not 0 <= row_in.source_row < len(current_rows) or row_in.source_row in used:
                raise TableEditError(f"Row {number}: source_row {row_in.source_row} is invalid.")
            used.add(row_in.source_row)
            source = current_rows[row_in.source_row]

        if all(_is_empty(row_in.cells.get(name)) for name in subs):
            continue  # a row with every cell cleared is dropped
        values: dict[str, Any] = {}
        cells: dict[str, dict[str, Any]] = {}
        for name, sub in subs.items():
            typed_in = row_in.cells.get(name)
            typed = type_check(sub, typed_in)
            if source is not None and _unchanged(typed, typed_in, source, name):
                values[name], cells[name] = source["values"].get(name), dict(source["cells"][name])
                continue
            if typed.status is Status.UNVERIFIED:
                typed = CheckResult(Status.UNVERIFIED, typed.value, EDITED_DETAIL)
            values[name], cells[name] = typed.value, _cell(typed, edited=True)
        rows.append(
            {
                "values": values,
                "cells": cells,
                "original_values": source["original_values"] if source else dict.fromkeys(subs),
                "page": source["page"] if source else None,
                "original_page": source["original_page"] if source else None,
                "source_text": source["source_text"] if source else None,
            }
        )
    return summarize(field, rows)


def _unchanged(typed: CheckResult, typed_in: Any, source: dict[str, Any], name: str) -> bool:
    """Whether the reviewer left this cell as it was in its source row."""
    before = Status(source["cells"][name]["status"])
    if typed.status is Status.INVALID or before is Status.INVALID:
        # An invalid cell has no value to compare: unchanged if the same text was resubmitted.
        return (
            typed.status is before
            and str(typed_in).strip() == str(source["original_values"].get(name)).strip()
        )
    return (typed.status is Status.MISSING) == (before is Status.MISSING) and (
        typed.value == source["values"].get(name)
    )
