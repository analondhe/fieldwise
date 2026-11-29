"""Instructions shared by every model client, so all providers are asked the same thing."""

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
from (a short span, typically the label and the value), or null if value is null.
- Never guess or infer a value that is not in the document. Return null instead.
- source_text must be copied character for character from the document; do not \
paraphrase, reformat, or combine text from different places."""


def field_list(schema: RuntimeSchema) -> str:
    lines = []
    for f in schema.fields:
        description = f.description.strip() or "(no description)"
        lines.append(f"- {f.name} ({type_hint(f.type)}): {description}")
    return "\n".join(lines)
