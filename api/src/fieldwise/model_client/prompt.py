"""Instructions shared by every model client, so all providers are asked the same thing."""

from collections.abc import Mapping

from fieldwise.fields import RuntimeSchema, type_hint

SYSTEM_PROMPT = """\
You extract specific fields from a PDF document for a data pipeline.

Rules:
- Extract only the fields in the schema. Each field has a description of what it means.
- For each field return:
  - value: the value exactly as printed in the document, or null if the document does not \
contain it. Do not reformat, convert, or normalize it: keep currency symbols, separators, \
and date formats as they appear. Include only the value, not its label. For list fields, \
return one array item per entry, each copied as printed.
  - page: the 1-based page number the value appears on, or null if value is null.
  - source_text: the exact text copied verbatim from the document that the value comes \
from: a short span from a single line that contains the value. Include the label only if \
it is on the same line; if the label is above the value or in another column, quote just \
the value's line. Null if value is null.
- Table fields return rows instead of a single value: one row per entry in the document \
(e.g. one per line item), in document order. For each row return its cells (each copied \
as printed, null if that cell is blank), the page, and source_text: that row's own line, \
copied exactly. Return an empty rows array if the document has no such rows.
- Never guess or infer a value that is not in the document. Return null instead.
- source_text must be copied character for character from the document; do not \
paraphrase, reformat, or combine text from different places."""


def field_list(schema: RuntimeSchema) -> str:
    lines = []
    for f in schema.fields:
        description = f.description.strip() or "(no description)"
        lines.append(f"- {f.name} ({type_hint(f.type)}): {description}")
        for sub in f.sub_fields or []:
            sub_description = sub.description.strip() or "(no description)"
            lines.append(f"    - {sub.name} ({type_hint(sub.type)}): {sub_description}")
    return "\n".join(lines)


def request_text(schema: RuntimeSchema, hints: Mapping[str, str] | None = None) -> str:
    """The user-turn instruction: the fields to extract, plus retry hints (ADR 0019)."""
    text = "Extract these fields from the document:\n" + field_list(schema)
    if hints:
        lines = [f"- {name}: {hint}" for name, hint in hints.items() if name in schema.names]
        text += (
            "\n\nThis is a second attempt for these fields. Automatic checks rejected the "
            "first attempt for these reasons:\n" + "\n".join(lines)
        )
    return text
