"""Exports of a confirmed run: JSON, or CSV/Parquet zips (ADR 0009, 0021).

Built only from stored values; nothing here calls the model. Every writer goes
through `exported_fields`, the output filter (ADR 0006).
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
    if fmt is ExportFormat.CSV:
        files = {
            "main.csv": _csv(_main_rows(snapshot, documents, fields, _csv_cell)),
            "lineage.csv": _csv(_lineage_rows(snapshot, documents, fields)),
        }
    else:
        files = {
            "main.parquet": _parquet(_main_table(snapshot, documents, fields)),
            "lineage.parquet": _parquet(_lineage_table(snapshot, documents, fields)),
        }
    files["manifest.json"] = json.dumps(
        _manifest(snapshot, fields, fmt, exported_at), indent=2, ensure_ascii=False
    ).encode()
    return ExportFile(f"fieldwise_{run_id}_{fmt.value}.zip", "application/zip", _zip(files))


# --- shared -----------------------------------------------------------------


def _row(snapshot: RunSnapshot, document_id: str, field: str) -> sqlite3.Row | None:
    return snapshot.values.get(document_id, {}).get(field)


def _value(row: sqlite3.Row | None) -> Any:
    return json.loads(row["value_json"]) if row else None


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
        "fields": [{"name": f.name, "type": f.type.value} for f in fields],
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
            "main": "One row per document: document_id, filename, one column per field.",
            "lineage": "One row per document and field: status, page, source text, "
            "original model value, edited, retried.",
        },
    }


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
                "name": f.name,
                "type": f.type.value,
                "description": f.description,
                "required": f.required,
            }
            for f in fields
        ],
        "documents": documents,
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


def _main_rows(snapshot, documents, fields, cell) -> list[list[Any]]:
    rows: list[list[Any]] = [["document_id", "filename", *[f.name for f in fields]]]
    for d in documents:
        rows.append(
            [d["id"], d["filename"]]
            + [cell(_value(_row(snapshot, d["id"], f.name)), f) for f in fields]
        )
    return rows


def _lineage_rows(snapshot, documents, fields) -> list[list[Any]]:
    rows: list[list[Any]] = [LINEAGE_COLUMNS]
    for d in documents:
        for f in fields:
            lineage = _lineage(_row(snapshot, d["id"], f.name))
            record = {"document_id": d["id"], "filename": d["filename"], "field": f.name, **lineage}
            rows.append([_csv_cell(record[c]) for c in LINEAGE_COLUMNS])
    return rows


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


def _lineage_table(snapshot, documents, fields) -> pa.Table:
    records = [
        {
            "document_id": d["id"],
            "filename": d["filename"],
            "field": f.name,
            **_lineage(_row(snapshot, d["id"], f.name)),
        }
        for d in documents
        for f in fields
    ]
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
