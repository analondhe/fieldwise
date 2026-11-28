"""Field definitions: validation and the runtime schema passed to the model client."""

import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model

from fieldwise.errors import ApiError

MAX_FIELDS = 50
NAME_PATTERN = r"^[A-Za-z_][A-Za-z0-9_]{0,63}$"


class FieldType(StrEnum):
    # Ticket 01 supports text only; ticket 02 adds number, money, date, boolean, list of text.
    TEXT = "text"


class FieldDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=NAME_PATTERN, description="Identifier-like: used as a column name.")
    type: FieldType = FieldType.TEXT
    description: str = Field(default="", max_length=1000)
    required: bool = False
    pattern: str | None = None
    allowed_values: list[str] | None = None


class FieldOutput(BaseModel):
    """What the model client returns for one field, before any checks."""

    model_config = ConfigDict(extra="ignore")

    value: str | None = None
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

    definitions: list[FieldDefinition] = []
    problems: list[dict[str, Any]] = []
    for index, item in enumerate(data):
        try:
            definitions.append(FieldDefinition.model_validate(item))
        except ValidationError as exc:
            for e in exc.errors():
                problems.append({"index": index, "loc": list(e["loc"]), "message": e["msg"]})
    seen: set[str] = set()
    for index, definition in enumerate(definitions):
        key = definition.name.lower()
        if key in seen:
            problems.append({"index": index, "loc": ["name"], "message": "Duplicate field name."})
        seen.add(key)
    if problems:
        raise fail("Some field definitions are invalid.", problems)
    return definitions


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
        properties = {
            f.name: {
                "type": "object",
                "description": f.description or f.name,
                "properties": {
                    "value": {"type": ["string", "null"]},
                    "page": {"type": ["integer", "null"]},
                    "source_text": {"type": ["string", "null"]},
                },
                "required": ["value", "page", "source_text"],
                "additionalProperties": False,
            }
            for f in self.fields
        }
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
        for index, name in enumerate(self.names):
            try:
                item = self.model.model_validate({name: raw.get(name)})
                parsed[name] = getattr(item, _attr(index)) or FieldOutput()
            except ValidationError:
                parsed[name] = FieldOutput()
        return parsed


def _attr(index: int) -> str:
    # User field names become aliases, so names like `json` or `copy` can't clash
    # with BaseModel attributes.
    return f"field_{index}"


def build_runtime_schema(definitions: list[FieldDefinition]) -> RuntimeSchema:
    model = create_model(
        "RuntimeSchema",
        __config__=ConfigDict(extra="ignore"),
        **{
            _attr(i): (FieldOutput | None, Field(default=None, alias=d.name))
            for i, d in enumerate(definitions)
        },
    )
    return RuntimeSchema(fields=tuple(definitions), model=model)
