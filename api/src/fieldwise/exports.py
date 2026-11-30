"""Exports of a confirmed run: JSON, or CSV/Parquet zips (ADR 0009, 0021).

Built only from stored values; nothing here calls the model. Every writer goes
through `exported_fields`, the output filter (ADR 0006). Table fields (ADR 0022) are
nested in JSON and get their own file per table in CSV/Parquet; table cells are read by
the sub-field definitions, never by the stored row's keys.
"""

import csv
import io
import json
import sqlite3
import zipfile
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from fieldwise.db import RunSnapshot
from fieldwise.fields import FieldDefinition, FieldType

FORMAT_VERSION = 1
LINEAGE_COLUMNS = [
    "document_id",
    "filename",
    "field",
    "row_index",
    "sub_field",
    "status",
    "status_detail",
    "page",
    "original_page",
    "source_text",
    "original_value",
    "edited",
    "retried",
]
# Fixed zip entry time, so the same confirmed run always produces the same bytes.
_ZIP_TIME = (2026, 1, 1, 0, 0, 0)


class ExportFormat(StrEnum):
    JSON = "json"
    CSV = "csv"
    PARQUET = "parquet"


@dataclass(frozen=True)
class ExportFile:
    filename: str
    media_type: str
    content: bytes


def exported_fields(snapshot: RunSnapshot) -> list[FieldDefinition]:
    """The output filter: fields defined for the run AND included at confirmation."""
    return [f for f in snapshot.fields if snapshot.included.get(f.name, False)]


def build_export(snapshot: RunSnapshot, fmt: ExportFormat, exported_at: str) -> ExportFile:
    run_id = snapshot.run["id"]
    fields = exported_fields(snapshot)
    if fmt is ExportFormat.JSON:
        body = json.dumps(_json_export(snapshot, fields, exported_at), indent=2, ensure_ascii=False)
        return ExportFile(f"fieldwise_{run_id}.json", "application/json", body.encode())

    documents = [d for d in snapshot.documents if d["state"] == "done"]
    scalars = [f for f in fields if f.type is not FieldType.TABLE]
    tables = [f for f in fields if f.type is FieldType.TABLE]
    lineage = _lineage_records(snapshot, documents, fields)
    if fmt is ExportFormat.CSV:
        files = {
            "main.csv": _csv(_main_rows(snapshot, documents, scalars)),
            "lineage.csv": _csv(
                [LINEAGE_COLUMNS] + [[_csv_cell(r[c]) for c in LINEAGE_COLUMNS] for r in lineage]
            ),
        }
        for t in tables:
            files[_table_path(t, fmt)] = _csv(_table_rows(snapshot, documents, t))
    else:
        files = {
            "main.parquet": _parquet(_main_table(snapshot, documents, scalars)),
            "lineage.parquet": _parquet(_lineage_table(lineage)),
        }
        for t in tables:
            files[_table_path(t, fmt)] = _parquet(_table_table(snapshot, documents, t))
    files["manifest.json"] = json.dumps(
        _manifest(snapshot, fields, fmt, exported_at), indent=2, ensure_ascii=False
    ).encode()
    return ExportFile(f"fieldwise_{run_id}_{fmt.value}.zip", "application/zip", _zip(files))


# --- shared -----------------------------------------------------------------


def _row(snapshot: RunSnapshot, document_id: str, field: str) -> sqlite3.Row | None:
    return snapshot.values.get(document_id, {}).get(field)


def _value(row: sqlite3.Row | None) -> Any:
    return json.loads(row["value_json"]) if row else None


def _table_path(field: FieldDefinition, fmt: ExportFormat) -> str:
    return f"tables/{field.name}.{fmt.value}"


def _subs(field: FieldDefinition) -> list[FieldDefinition]:
    assert field.sub_fields
    return field.sub_fields


def _table_value(row: sqlite3.Row | None) -> list[dict[str, Any]]:
    """A table field's stored rows (an empty list when it has none)."""
    return _value(row) or []


def _lineage(row: sqlite3.Row | None) -> dict[str, Any]:
    if row is None:
        return {
            "status": "missing",
            "status_detail": None,
            "page": None,
            "original_page": None,
            "source_text": None,
            "original_value": None,
            "edited": False,
            "retried": False,
        }
    return {
        "status": row["status"],
        "status_detail": row["status_detail"],
        "page": row["page"],
        "original_page": row["original_page"],
        "source_text": row["source_text"],
        "original_value": json.loads(row["original_value_json"]),
        "edited": bool(row["edited"]),
        "retried": bool(row["retried"]),
    }


def _manifest(
    snapshot: RunSnapshot, fields: list[FieldDefinition], fmt: ExportFormat, exported_at: str
) -> dict[str, Any]:
    exported = {f.name for f in fields}
    return {
        "format_version": FORMAT_VERSION,
        "format": fmt.value,
        "run_id": snapshot.run["id"],
        "confirmed_at": snapshot.run["confirmed_at"],
        "exported_at": exported_at,
        "fields": [_field_summary(f) for f in fields],
        "excluded_fields": [f.name for f in snapshot.fields if f.name not in exported],
        "documents": [
            {"document_id": d["id"], "filename": d["filename"]}
            for d in snapshot.documents
            if d["state"] == "done"
        ],
        "failed_documents": [
            {"document_id": d["id"], "filename": d["filename"], "error": d["error"]}
            for d in snapshot.documents
            if d["state"] == "failed"
        ],
        "files": {
            "main": "One row per document: document_id, filename, one column per field "
            "that is not a table.",
            "lineage": "One row per document and field, plus one per table cell (row_index, "
            "sub_field): status, page, source text, original model value, edited, retried.",
            "tables": {t.name: _table_path(t, fmt) for t in fields if t.type is FieldType.TABLE},
        },
    }


def _field_summary(f: FieldDefinition) -> dict[str, Any]:
    summary: dict[str, Any] = {"name": f.name, "type": f.type.value}
    if f.type is FieldType.TABLE:
        summary["sub_fields"] = [{"name": s.name, "type": s.type.value} for s in _subs(f)]
    return summary


# --- JSON -------------------------------------------------------------------


def _json_export(
    snapshot: RunSnapshot, fields: list[FieldDefinition], exported_at: str
) -> dict[str, Any]:
    documents = []
    for d in snapshot.documents:
        values = None
        if d["state"] == "done":
            values = {}
            for f in fields:
                row = _row(snapshot, d["id"], f.name)
                if f.type is FieldType.TABLE:
                    values[f.name] = _json_table(f, row)
                else:
                    values[f.name] = {"value": _value(row), **_lineage(row)}
        documents.append(
            {
                "document_id": d["id"],
                "filename": d["filename"],
                "state": d["state"],
                "error": d["error"],
                "fields": values,
            }
        )
    return {
        "format_version": FORMAT_VERSION,
        "run_id": snapshot.run["id"],
        "confirmed_at": snapshot.run["confirmed_at"],
        "exported_at": exported_at,
        "fields": [
            {
                **_field_summary(f),
                "description": f.description,
                "required": f.required,
            }
            for f in fields
        ],
        "documents": documents,
    }


def _json_table(field: FieldDefinition, row: sqlite3.Row | None) -> dict[str, Any]:
    """A table field: its status and flags, and its rows with per-cell lineage."""
    lineage = _lineage(row)
    return {
        "status": lineage["status"],
        "status_detail": lineage["status_detail"],
        "edited": lineage["edited"],
        "retried": lineage["retried"],
        "rows": [
            {
                "row_index": index,
                "values": {s.name: r["values"].get(s.name) for s in _subs(field)},
                "cells": {
                    s.name: {
                        "status": r["cells"][s.name]["status"],
                        "status_detail": r["cells"][s.name]["detail"],
                        "edited": r["cells"][s.name].get("edited", False),
                        "original_value": r["original_values"].get(s.name),
                    }
                    for s in _subs(field)
                },
                "page": r["page"],
                "original_page": r["original_page"],
                "source_text": r["source_text"],
            }
            for index, r in enumerate(_table_value(row))
        ],
    }


# --- CSV --------------------------------------------------------------------


def _csv_cell(value: Any, _field: FieldDefinition | None = None) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _main_rows(snapshot, documents, fields) -> list[list[Any]]:
    rows: list[list[Any]] = [["document_id", "filename", *[f.name for f in fields]]]
    for d in documents:
        rows.append(
            [d["id"], d["filename"]]
            + [_csv_cell(_value(_row(snapshot, d["id"], f.name))) for f in fields]
        )
    return rows


def _table_rows(snapshot, documents, field: FieldDefinition) -> list[list[Any]]:
    subs = _subs(field)
    rows: list[list[Any]] = [["document_id", "row_index", *[s.name for s in subs]]]
    for d in documents:
        for index, r in enumerate(_table_value(_row(snapshot, d["id"], field.name))):
            rows.append([d["id"], index, *[_csv_cell(r["values"].get(s.name)) for s in subs]])
    return rows


def _lineage_records(snapshot, documents, fields) -> list[dict[str, Any]]:
    """One record per document × field, plus one per table cell after its table's record."""
    records: list[dict[str, Any]] = []
    for d in documents:
        base = {"document_id": d["id"], "filename": d["filename"]}
        for f in fields:
            row = _row(snapshot, d["id"], f.name)
            lineage = _lineage(row)
            if f.type is not FieldType.TABLE:
                records.append(
                    {**base, "field": f.name, "row_index": None, "sub_field": None, **lineage}
                )
                continue
            records.append(
                {
                    **base,
                    "field": f.name,
                    "row_index": None,
                    "sub_field": None,
                    **lineage,
                    "page": None,
                    "original_page": None,
                    "source_text": None,
                    "original_value": None,  # per cell, below
                }
            )
            for index, r in enumerate(_table_value(row)):
                for s in _subs(f):
                    cell = r["cells"][s.name]
                    records.append(
                        {
                            **base,
                            "field": f.name,
                            "row_index": index,
                            "sub_field": s.name,
                            "status": cell["status"],
                            "status_detail": cell["detail"],
                            "page": r["page"],
                            "original_page": r["original_page"],
                            "source_text": r["source_text"],
                            "original_value": r["original_values"].get(s.name),
                            "edited": bool(cell.get("edited", False)),
                            "retried": lineage["retried"],
                        }
                    )
    return records


def _csv(rows: list[list[Any]]) -> bytes:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows(rows)
    return buffer.getvalue().encode("utf-8")


# --- Parquet ----------------------------------------------------------------


def _money_type(values: list[Any]) -> pa.DataType:
    scale = 2
    for v in values:
        if v is not None:
            exponent = Decimal(str(v)).as_tuple().exponent
            if isinstance(exponent, int):
                scale = max(scale, -exponent)
    return pa.decimal128(38, scale)


def _arrow_column(field: FieldDefinition, values: list[Any]) -> tuple[pa.DataType, list[Any]]:
    match field.type:
        case FieldType.NUMBER:
            return pa.float64(), [float(v) if v is not None else None for v in values]
        case FieldType.MONEY:
            return _money_type(values), [Decimal(str(v)) if v is not None else None for v in values]
        case FieldType.DATE:
            return pa.date32(), [date.fromisoformat(v) if v is not None else None for v in values]
        case FieldType.BOOLEAN:
            return pa.bool_(), values
        case FieldType.LIST_OF_TEXT:
            return pa.list_(pa.string()), values
        case _:
            return pa.string(), values


def _table_table(snapshot, documents, field: FieldDefinition) -> pa.Table:
    document_ids: list[str] = []
    indexes: list[int] = []
    rows: list[dict[str, Any]] = []
    for d in documents:
        for index, r in enumerate(_table_value(_row(snapshot, d["id"], field.name))):
            document_ids.append(d["id"])
            indexes.append(index)
            rows.append(r["values"])
    columns: dict[str, pa.Array] = {
        "document_id": pa.array(document_ids, pa.string()),
        "row_index": pa.array(indexes, pa.int32()),
    }
    for s in _subs(field):
        arrow_type, values = _arrow_column(s, [r.get(s.name) for r in rows])
        columns[s.name] = pa.array(values, arrow_type)
    return pa.table(columns)


def _main_table(snapshot, documents, fields) -> pa.Table:
    columns: dict[str, pa.Array] = {
        "document_id": pa.array([d["id"] for d in documents], pa.string()),
        "filename": pa.array([d["filename"] for d in documents], pa.string()),
    }
    for f in fields:
        arrow_type, values = _arrow_column(
            f, [_value(_row(snapshot, d["id"], f.name)) for d in documents]
        )
        columns[f.name] = pa.array(values, arrow_type)
    return pa.table(columns)


def _lineage_table(records: list[dict[str, Any]]) -> pa.Table:
    records = [dict(r) for r in records]
    for r in records:
        original = r["original_value"]
        r["original_value"] = (
            json.dumps(original, ensure_ascii=False)
            if isinstance(original, list)
            else (None if original is None else str(original))
        )
    schema = pa.schema(
        [
            ("document_id", pa.string()),
            ("filename", pa.string()),
            ("field", pa.string()),
            ("row_index", pa.int32()),
            ("sub_field", pa.string()),
            ("status", pa.string()),
            ("status_detail", pa.string()),
            ("page", pa.int32()),
            ("original_page", pa.int32()),
            ("source_text", pa.string()),
            ("original_value", pa.string()),
            ("edited", pa.bool_()),
            ("retried", pa.bool_()),
        ]
    )
    return pa.Table.from_pylist(records, schema=schema)


def _parquet(table: pa.Table) -> bytes:
    buffer = io.BytesIO()
    pq.write_table(table, buffer)
    return buffer.getvalue()


def _zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            info = zipfile.ZipInfo(name, date_time=_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content)
    return buffer.getvalue()
