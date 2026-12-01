"""The golden set: hand-labeled documents with field definitions and expected values."""

import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from fieldwise.fields import FieldDefinition


@dataclass(frozen=True)
class GoldenDocument:
    id: str
    path: Path
    kind: str
    source: str
    license: str
    fields: list[FieldDefinition]
    expected: dict[str, Any]

    @property
    def fields_json(self) -> list[dict[str, Any]]:
        """The field definitions as the API takes them."""
        return [f.model_dump(mode="json", exclude_none=True) for f in self.fields]


class GoldenError(Exception):
    """The golden file is malformed."""


def load_golden(path: Path) -> list[GoldenDocument]:
    data = yaml.safe_load(path.read_text())
    documents = []
    for entry in data.get("documents") or []:
        doc_id = entry.get("id", "?")
        fields = [FieldDefinition.model_validate(f) for f in entry["fields"]]
        expected = {k: _plain(v) for k, v in (entry.get("expected") or {}).items()}
        names = {f.name for f in fields}
        if set(expected) != names:
            raise GoldenError(
                f"{doc_id}: expected values must cover exactly the defined fields "
                f"(missing: {sorted(names - set(expected))}, "
                f"unknown: {sorted(set(expected) - names)})."
            )
        file = (path.parent / entry["file"]).resolve()
        if not file.is_file():
            raise GoldenError(f"{doc_id}: file not found: {file}")
        documents.append(
            GoldenDocument(
                id=doc_id,
                path=file,
                kind=entry.get("kind", ""),
                source=entry.get("source", ""),
                license=entry.get("license", ""),
                fields=fields,
                expected=expected,
            )
        )
    ids = [d.id for d in documents]
    if len(ids) != len(set(ids)):
        raise GoldenError("Document IDs must be unique.")
    return documents


def _plain(value: Any) -> Any:
    """YAML reads 2023-03-20 as a date; the API returns ISO strings."""
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value
