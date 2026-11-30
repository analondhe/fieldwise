"""Field definitions: validation and the runtime schema passed to the model client."""

import json
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model, model_validator

from fieldwise.errors import ApiError

MAX_FIELDS = 50
MAX_ALLOWED_VALUES = 200
MAX_PATTERN_LENGTH = 500
NAME_PATTERN = r"^[A-Za-z_][A-Za-z0-9_]{0,63}$"


class FieldType(StrEnum):
    TEXT = "text"
    NUMBER = "number"
    MONEY = "money"
    DATE = "date"
    BOOLEAN = "boolean"
    LIST_OF_TEXT = "list_of_text"
    TABLE = "table"


# A table's sub-fields hold one value per cell (ADR 0022): no lists, no nested tables.
SUB_FIELD_TYPES = {
    FieldType.TEXT,
    FieldType.NUMBER,
    FieldType.MONEY,
    FieldType.DATE,
    FieldType.BOOLEAN,
}
MAX_SUB_FIELDS = 30


# Pattern and allowed values constrain text; for list of text they apply to each item.
CONSTRAINABLE_TYPES = {FieldType.TEXT, FieldType.LIST_OF_TEXT}


class FieldDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=NAME_PATTERN, description="Identifier-like: used as a column name.")
    type: FieldType = FieldType.TEXT
    description: str = Field(default="", max_length=1000)
    required: bool = False
    pattern: str | None = Field(default=None, max_length=MAX_PATTERN_LENGTH)
    allowed_values: list[str] | None = Field(default=None, max_length=MAX_ALLOWED_VALUES)
    sub_fields: list["FieldDefinition"] | None = Field(default=None, max_length=MAX_SUB_FIELDS)

    @model_validator(mode="after")
    def _check_sub_fields(self) -> Self:
        if self.type is not FieldType.TABLE:
            if self.sub_fields is not None:
                raise ValueError("Only table fields have sub-fields.")
            return self
        if not self.sub_fields:
            raise ValueError("A table field needs at least one sub-field.")
        seen: set[str] = set()
        for sub in self.sub_fields:
            if sub.type not in SUB_FIELD_TYPES:
                raise ValueError(
                    f"Sub-field {sub.name!r}: a table cell must be text, number, money, date, "
                    "or boolean (no lists or nested tables)."
                )
            if sub.name.lower() in seen:
                raise ValueError(f"Duplicate sub-field name {sub.name!r}.")
            seen.add(sub.name.lower())
        return self

    @model_validator(mode="after")
    def _check_constraints(self) -> Self:
        if self.pattern is not None:
            if self.pattern == "":
                self.pattern = None
            elif self.type not in CONSTRAINABLE_TYPES:
                raise ValueError("A pattern applies only to text and list_of_text fields.")
            else:
                try:
                    re.compile(self.pattern)
                except re.error as exc:
                    raise ValueError(f"Pattern is not a valid regular expression: {exc}.") from None
        if self.allowed_values is not None:
            if self.type not in CONSTRAINABLE_TYPES:
                raise ValueError("Allowed values apply only to text and list_of_text fields.")
            cleaned = [" ".join(v.split()) for v in self.allowed_values]
            if not cleaned or any(not v for v in cleaned):
                raise ValueError("Allowed values must be a non-empty list of non-empty strings.")
            if len({v.casefold() for v in cleaned}) != len(cleaned):
                raise ValueError("Allowed values must be unique (ignoring case).")
            self.allowed_values = cleaned
        return self


class FieldOutput(BaseModel):
    """What the model client returns for one field, before any checks.

    `value` is the value as printed in the document (ADR 0016): a string, or a list of
    strings for list_of_text. It is typed loosely because the type check, not parsing,
    decides what is acceptable.
    """

    model_config = ConfigDict(extra="ignore")

    value: Any = None
    page: int | None = None
    source_text: str | None = None


def parse_field_definitions(raw: str | None) -> list[FieldDefinition]:
    """Parse the `fields` form value (a JSON array) or raise `invalid_field_definitions`."""

    def fail(message: str, details: Any = None) -> ApiError:
        return ApiError(422, "invalid_field_definitions", message, details)

    if raw is None or not raw.strip():
        raise fail("Provide at least one field definition in `fields`.")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise fail(f"`fields` must be a JSON array: {exc.msg}.") from None
    if not isinstance(data, list) or not data:
        raise fail("`fields` must be a non-empty JSON array.")
    if len(data) > MAX_FIELDS:
        raise fail(f"At most {MAX_FIELDS} fields per run.")

    definitions: list[tuple[int, FieldDefinition]] = []
    problems: list[dict[str, Any]] = []
    for index, item in enumerate(data):
        try:
            definitions.append((index, FieldDefinition.model_validate(item)))
        except ValidationError as exc:
            for e in exc.errors():
                message = e["msg"].removeprefix("Value error, ")
                problems.append({"index": index, "loc": list(e["loc"]), "message": message})
    seen: set[str] = set()
    for index, definition in definitions:
        key = definition.name.lower()
        if key in seen:
            problems.append({"index": index, "loc": ["name"], "message": "Duplicate field name."})
        seen.add(key)
    if problems:
        raise fail("Some field definitions are invalid.", problems)
    return [d for _, d in definitions]


class RowOutput(BaseModel):
    """One table row as the model returns it: cells as printed, plus the row's lineage."""

    model_config = ConfigDict(extra="ignore")

    cells: dict[str, Any] = Field(default_factory=dict)
    page: int | None = None
    source_text: str | None = None


class TableOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    rows: list[RowOutput] = Field(default_factory=list)


def _value_schema(field_type: FieldType) -> dict[str, Any]:
    if field_type is FieldType.LIST_OF_TEXT:
        return {"type": ["array", "null"], "items": {"type": "string"}}
    return {"type": ["string", "null"]}


_LINEAGE_SCHEMA = {
    "page": {"type": ["integer", "null"]},
    "source_text": {"type": ["string", "null"]},
}


def _field_schema(f: "FieldDefinition") -> dict[str, Any]:
    if f.type is FieldType.TABLE:
        assert f.sub_fields
        cells = {
            "type": "object",
            "properties": {
                s.name: {**_value_schema(s.type), "description": s.description or s.name}
                for s in f.sub_fields
            },
            "required": [s.name for s in f.sub_fields],
            "additionalProperties": False,
        }
        row = {
            "type": "object",
            "properties": {"cells": cells, **_LINEAGE_SCHEMA},
            "required": ["cells", "page", "source_text"],
            "additionalProperties": False,
        }
        return {
            "type": "object",
            "description": f.description or f.name,
            "properties": {"rows": {"type": "array", "items": row}},
            "required": ["rows"],
            "additionalProperties": False,
        }
    return {
        "type": "object",
        "description": f.description or f.name,
        "properties": {"value": _value_schema(f.type), **_LINEAGE_SCHEMA},
        "required": ["value", "page", "source_text"],
        "additionalProperties": False,
    }


_TYPE_HINTS = {
    FieldType.TEXT: "text",
    FieldType.NUMBER: "a number, copied as printed, without any unit after it",
    FieldType.MONEY: "an amount of money, copied as printed (with any currency symbol)",
    FieldType.DATE: "a date, copied as printed",
    FieldType.BOOLEAN: "a yes/no value or checkbox, copied as printed",
    FieldType.LIST_OF_TEXT: "a list: one array item per entry, each copied as printed",
    FieldType.TABLE: "a table: one row per entry, each cell copied as printed",
}


def type_hint(field_type: FieldType) -> str:
    return _TYPE_HINTS[field_type]


@dataclass(frozen=True)
class RuntimeSchema:
    """The structured-output schema built from a run's field definitions."""

    fields: tuple[FieldDefinition, ...]
    model: type[BaseModel]

    @property
    def names(self) -> list[str]:
        return [f.name for f in self.fields]

    def json_schema(self) -> dict[str, Any]:
        """A strict JSON schema: every defined field, nothing else, nullable values."""
        properties = {f.name: _field_schema(f) for f in self.fields}
        return {
            "type": "object",
            "properties": properties,
            "required": self.names,
            "additionalProperties": False,
        }

    def parse(self, raw: Any) -> dict[str, FieldOutput]:
        """Output filter at extraction time (ADR 0006).

        Returns exactly one entry per defined field. Keys the model returned that were
        not defined are never read. A defined field whose output is malformed is
        treated as absent.
        """
        raw = raw if isinstance(raw, dict) else {}
        parsed: dict[str, FieldOutput] = {}
        for index, f in enumerate(self.fields):
            try:
                item = getattr(self.model.model_validate({f.name: raw.get(f.name)}), _attr(index))
            except ValidationError:
                item = None
            if isinstance(item, TableOutput):
                item = _table_output(f, item)
            parsed[f.name] = item or FieldOutput()
        return parsed


def _table_output(field: "FieldDefinition", table: TableOutput) -> FieldOutput:
    """A table as a FieldOutput whose value is its rows, keeping only defined sub-fields."""
    assert field.sub_fields
    rows = [
        {
            "cells": {s.name: row.cells.get(s.name) for s in field.sub_fields},
            "page": row.page,
            "source_text": row.source_text,
        }
        for row in table.rows
    ]
    return FieldOutput(value=rows or None)


def _attr(index: int) -> str:
    # User field names become aliases, so names like `json` or `copy` can't clash
    # with BaseModel attributes.
    return f"field_{index}"


def build_runtime_schema(definitions: list[FieldDefinition]) -> RuntimeSchema:
    model = create_model(
        "RuntimeSchema",
        __config__=ConfigDict(extra="ignore"),
        **{
            _attr(i): (
                (TableOutput if d.type is FieldType.TABLE else FieldOutput) | None,
                Field(default=None, alias=d.name),
            )
            for i, d in enumerate(definitions)
        },
    )
    return RuntimeSchema(fields=tuple(definitions), model=model)
