"""Local PDF handling with pdfplumber. Used to validate uploads and, from ticket 03,
to build the text layer for the source check (ADR 0004). Never used for extraction."""

import io

import pdfplumber


class UnreadablePdf(Exception):
    pass


def page_count(content: bytes) -> int:
    """Return the page count, or raise UnreadablePdf."""
    if not content.startswith(b"%PDF-"):
        raise UnreadablePdf("not a PDF")
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            count = len(pdf.pages)
    except Exception as exc:  # pdfminer raises a wide range of errors on corrupt files
        raise UnreadablePdf(str(exc) or type(exc).__name__) from exc
    if count == 0:
        raise UnreadablePdf("the PDF has no pages")
    return count
