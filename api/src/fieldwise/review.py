"""Review: validate reviewer changes and turn them into checked cell changes (ADR 0020)."""

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from fieldwise.checks import CheckResult, Status, type_check
from fieldwise.db import CellChange, RunSnapshot
from fieldwise.errors import ApiError
from fieldwise.fields import FieldType
from fieldwise.tables import EDITED_DETAIL, TableEditError, check_table_edit


class CellEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    field: str
    # What the reviewer typed; any format the type check accepts. For a table field: the
    # full list of rows, each {"cells": {...}, "source_row": index or null} (ADR 0022).
    value: Any = None
    revert: bool = False  # restore the model's value instead


class FieldSelectionChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    included: bool


class ResultsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edits: list[CellEdit] = Field(default_factory=list, max_length=1000)
    fields: dict[str, FieldSelectionChange] = Field(default_factory=dict)


def state_error(state: str) -> ApiError:
    """Why a run in `state` can't be reviewed."""
    if state == "confirmed":
        return ApiError(
            409, "run_confirmed", "The run is confirmed; its results can no longer change."
        )
    return ApiError(
        409,
        "run_not_ready",
        f"Run is {state}; results can be reviewed once it is ready_for_review.",
    )


def plan_changes(
    snapshot: RunSnapshot, patch: ResultsPatch
) -> tuple[list[CellChange], dict[str, bool]]:
    """Validate every change, then check each edit. Raises 422 listing all problems."""
    definitions = {f.name: f for f in snapshot.fields}
    documents = {d["id"]: d for d in snapshot.documents}
    problems: list[dict[str, Any]] = []
    changes: list[CellChange] = []

    for index, edit in enumerate(patch.edits):
        where = {"index": index, "document_id": edit.document_id, "field": edit.field}
        document = documents.get(edit.document_id)
        definition = definitions.get(edit.field)
        if document is None:
            problems.append({**where, "message": "No such document in this run."})
        elif definition is None:
            problems.append({**where, "message": "No such field in this run."})
        elif document["state"] != "done":
            problems.append({**where, "message": "The document failed, so it has no values."})
        elif edit.revert:
            changes.append(CellChange(edit.document_id, edit.field, None, None))
        elif definition.type is FieldType.TABLE:
            row = snapshot.values.get(edit.document_id, {}).get(edit.field)
            current = json.loads(row["value_json"]) if row else None
            try:
                check = check_table_edit(definition, edit.value, current)
            except TableEditError as exc:
                problems.append({**where, "message": str(exc)})
            else:
                changes.append(CellChange(edit.document_id, edit.field, edit.value, check))
        else:
            changes.append(
                CellChange(edit.document_id, edit.field, edit.value, check_edit(definition, edit))
            )

    for name in patch.fields:
        if name not in definitions:
            problems.append({"field": name, "message": "No such field in this run."})

    if problems:
        raise ApiError(422, "invalid_review_changes", "Some changes can't be applied.", problems)
    return changes, {name: c.included for name, c in patch.fields.items()}


def check_edit(definition, edit: CellEdit) -> CheckResult:
    """Type/constraint check only; the source check isn't re-run on edits (ADR 0020)."""
    result = type_check(definition, edit.value)
    if result.status is Status.UNVERIFIED:
        return CheckResult(Status.UNVERIFIED, result.value, EDITED_DETAIL)
    return result
