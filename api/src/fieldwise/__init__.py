"""Fieldwise API: extract user-selected fields from PDFs."""


def main() -> None:
    """Run the API with uvicorn (single process: the worker thread lives in it, ADR 0014)."""
    import uvicorn

    uvicorn.run("fieldwise.app:create_app", factory=True, host="0.0.0.0", port=8000)
