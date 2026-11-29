"""Checks that assign each extracted value a status (ADR 0005). Pure functions, no I/O.

The type check parses the value as printed (ADR 0016), normalizes it, and applies the
field's constraints. It never guesses: a value with two plausible readings is invalid.
The source check (ticket 03) decides between `unverified` and `verified`.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Any

from fieldwise.fields import FieldDefinition, FieldType


class Status(StrEnum):
    MISSING = "missing"
    INVALID = "invalid"
    UNVERIFIED = "unverified"
    VERIFIED = "verified"


@dataclass(frozen=True)
class CheckResult:
    status: Status
    value: Any  # normalized, JSON-ready; None when missing or unparseable
    detail: str | None = None  # why the value is missing or invalid


class _Invalid(Exception):
    pass


def type_check(field: FieldDefinition, raw: Any) -> CheckResult:
    """Normalize `raw` for the field's type and apply its constraints."""
    if _is_empty(raw):
        detail = "Required field not found in the document." if field.required else None
        return CheckResult(Status.MISSING, None, detail)
    try:
        value = _normalize(field.type, raw)
    except _Invalid as exc:
        return CheckResult(Status.INVALID, None, str(exc))
    if value is None:  # e.g. a list whose items were all blank
        detail = "Required field not found in the document." if field.required else None
        return CheckResult(Status.MISSING, None, detail)

    value, problem = _apply_constraints(field, value)
    if problem:
        return CheckResult(Status.INVALID, value, problem)
    return CheckResult(Status.UNVERIFIED, value)


# --- emptiness --------------------------------------------------------------


def _is_empty(raw: Any) -> bool:
    if raw is None:
        return True
    if isinstance(raw, str):
        return not raw.strip()
    if isinstance(raw, list):
        return all(_is_empty(item) for item in raw)
    return False


# --- normalization by type --------------------------------------------------


def _normalize(field_type: FieldType, raw: Any) -> Any:
    if field_type is FieldType.LIST_OF_TEXT:
        items = raw if isinstance(raw, list) else [raw]
        cleaned = [_text(_scalar(item)) for item in items if not _is_empty(item)]
        return cleaned or None
    if isinstance(raw, list):
        raise _Invalid("Expected a single value, got a list.")
    text = _text(_scalar(raw))
    match field_type:
        case FieldType.TEXT:
            return text
        case FieldType.NUMBER:
            return _number_json(_parse_decimal(text, allow_percent=True, allow_currency=False))
        case FieldType.MONEY:
            return _money_json(_parse_decimal(text, allow_percent=False, allow_currency=True))
        case FieldType.DATE:
            return _parse_date(text).isoformat()
        case FieldType.BOOLEAN:
            return _parse_boolean(text)
    raise _Invalid(f"Unsupported field type {field_type}.")  # pragma: no cover


def _scalar(raw: Any) -> str:
    if isinstance(raw, bool):
        return "true" if raw else "false"
    if isinstance(raw, (int, float, str)):
        return str(raw)
    raise _Invalid("Expected text.")


def _text(value: str) -> str:
    return " ".join(value.split())


# --- numbers and money ------------------------------------------------------

_CURRENCY = r"(?:[A-Z]{1,3}\$|[A-Z]{3}|Rs\.?|kr\.?|[$€£¥₹₩₽₺₪₫฿₦])"
_LEADING_CURRENCY = re.compile(rf"^{_CURRENCY}\s*")
_TRAILING_CURRENCY = re.compile(rf"\s*{_CURRENCY}$")
_MINUS = "-−–"


def _strip_sign(s: str) -> tuple[str, bool]:
    s = s.strip()
    if s.startswith("(") and s.endswith(")"):
        return s[1:-1].strip(), True
    if s and s[0] in _MINUS:
        return s[1:].strip(), True
    if s and s[-1] in _MINUS:
        return s[:-1].strip(), True
    if s.startswith("+"):
        return s[1:].strip(), False
    return s, False


def _parse_decimal(text: str, *, allow_percent: bool, allow_currency: bool) -> Decimal:
    s, negative = _strip_sign(text)
    if allow_currency:
        stripped = _TRAILING_CURRENCY.sub("", _LEADING_CURRENCY.sub("", s))
        s = stripped
        s, inner_negative = _strip_sign(s)  # "$-5.00" or "-$5.00"
        negative = negative or inner_negative
    if allow_percent and s.endswith("%"):
        s = s[:-1].strip()
    s = re.sub(r"[\s'’]", "", s)  # spaces and apostrophes group digits (1 234, 1'234)
    if not s or not re.fullmatch(r"[0-9.,]+", s) or not re.search(r"\d", s):
        kind = "an amount of money" if allow_currency else "a number"
        raise _Invalid(f"“{text}” is not {kind}.")
    number = _resolve_separators(s, text)
    try:
        result = Decimal(number)
    except InvalidOperation:  # pragma: no cover - _resolve_separators returns digits
        raise _Invalid(f"“{text}” is not a number.") from None
    return -result if negative else result


def _resolve_separators(s: str, original: str) -> str:
    """Return a plain `123.45` string, deciding which separator is the decimal mark."""
    has_comma, has_dot = "," in s, "." in s
    if has_comma and has_dot:
        decimal_mark = "," if s.rfind(",") > s.rfind(".") else "."
        group_mark = "." if decimal_mark == "," else ","
        integer, _, fraction = s.rpartition(decimal_mark)
        if decimal_mark in integer or group_mark in fraction or not fraction:
            raise _Invalid(f"“{original}” has misplaced separators.")
        return _ungroup(integer, group_mark, original) + "." + fraction
    if has_comma or has_dot:
        mark = "," if has_comma else "."
        if s.count(mark) > 1:
            return _ungroup(s, mark, original)
        integer, _, fraction = s.partition(mark)
        if len(fraction) == 3 and integer and integer != "0" and len(integer) <= 3:
            raise _Invalid(
                f"“{original}” is ambiguous: “{mark}” could be a thousands separator or a "
                "decimal mark."
            )
        return (integer or "0") + ("." + fraction if fraction else "")
    return s


def _ungroup(integer: str, mark: str, original: str) -> str:
    groups = integer.split(mark)
    first, rest = groups[0], groups[1:]
    valid = (
        1 <= len(first) <= 3
        and first.isdigit()
        and rest
        and len(rest[-1]) == 3
        and all(len(g) in (2, 3) and g.isdigit() for g in rest)  # 2 allows lakh grouping
    )
    if not valid:
        raise _Invalid(f"“{original}” has misplaced separators.")
    return "".join(groups)


def _number_json(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() else float(value)


def _money_json(value: Decimal) -> str:
    # Money is a decimal string so no precision is lost (ADR 0009: decimal in Parquet).
    return format(value, "f")


# --- dates ------------------------------------------------------------------

_MONTHS = {
    name: number
    for number, names in enumerate(
        [
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ],
        start=1,
    )
    for name in names
}
_WEEKDAY = re.compile(
    r"^(?:mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)(?:day|nesday|sday|urday)?\.?,?\s+",
    re.IGNORECASE,
)
_ORDINAL = r"(?:st|nd|rd|th)?"
_SEP = r"[\s\-/.,]+"
_ISO = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[T ][\d:.]+Z?)?$")
_NUMERIC = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})$")
_DAY_MONTH_YEAR = re.compile(rf"^(\d{{1,2}}){_ORDINAL}{_SEP}([A-Za-z]+){_SEP}(\d{{4}}|\d{{2}})$")
_MONTH_DAY_YEAR = re.compile(rf"^([A-Za-z]+){_SEP}(\d{{1,2}}){_ORDINAL}{_SEP}(\d{{4}}|\d{{2}})$")


def _year(text: str) -> int:
    year = int(text)
    if len(text) == 2:
        return 2000 + year if year < 70 else 1900 + year
    return year


def _month(name: str, original: str) -> int:
    month = _MONTHS.get(name.lower())
    if month is None:
        raise _Invalid(f"“{original}” is not a date.")
    return month


def _parse_date(text: str) -> date:
    s = _WEEKDAY.sub("", text.strip().rstrip("."))
    s = re.sub(r"^the\s+|\s+of\s+", " ", s, flags=re.IGNORECASE).strip()

    if m := _ISO.match(s):
        y, mo, d = int(m[1]), int(m[2]), int(m[3])
    elif m := _NUMERIC.match(s):
        a, b, y = int(m[1]), int(m[2]), _year(m[3])
        if a > 12 and b <= 12:
            d, mo = a, b
        elif b > 12 and a <= 12:
            mo, d = a, b
        elif a == b:
            d = mo = a
        else:
            raise _Invalid(
                f"“{text}” is ambiguous: it could be day/month or month/day."
                if a <= 12 and b <= 12
                else f"“{text}” is not a date."
            )
    elif m := _DAY_MONTH_YEAR.match(s):
        d, mo, y = int(m[1]), _month(m[2], text), _year(m[3])
    elif m := _MONTH_DAY_YEAR.match(s):
        mo, d, y = _month(m[1], text), int(m[2]), _year(m[3])
    else:
        raise _Invalid(f"“{text}” is not a date.")
    try:
        return date(y, mo, d)
    except ValueError:
        raise _Invalid(f"“{text}” is not a real calendar date.") from None


# --- booleans ---------------------------------------------------------------

_TRUE = {"true", "yes", "y", "1", "x", "checked", "on", "✓", "✔", "☑", "☒", "✅"}
_FALSE = {"false", "no", "n", "0", "unchecked", "off", "☐", "✗", "✘"}


def _parse_boolean(text: str) -> bool:
    key = text.strip().strip(".").lower()
    if key in _TRUE:
        return True
    if key in _FALSE:
        return False
    raise _Invalid(f"“{text}” is not a yes/no value.")


# --- constraints ------------------------------------------------------------


def _apply_constraints(field: FieldDefinition, value: Any) -> tuple[Any, str | None]:
    """Return the (possibly canonicalized) value and the first problem, if any."""
    if field.type not in (FieldType.TEXT, FieldType.LIST_OF_TEXT):
        return value, None
    items = value if isinstance(value, list) else [value]
    checked: list[str] = []
    problem: str | None = None
    for item in items:
        item, item_problem = _check_text(field, item)
        checked.append(item)
        problem = problem or item_problem
    return (checked if isinstance(value, list) else checked[0]), problem


def _check_text(field: FieldDefinition, item: str) -> tuple[str, str | None]:
    if field.allowed_values is not None:
        canonical = {v.casefold(): v for v in field.allowed_values}
        match = canonical.get(item.casefold())
        if match is None:
            return item, f"“{item}” is not one of the allowed values."
        item = match
    if field.pattern is not None and re.fullmatch(field.pattern, item) is None:
        return item, f"“{item}” does not match the pattern {field.pattern}."
    return item, None
