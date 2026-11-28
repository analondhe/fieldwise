"""Uploaded PDFs on local disk, under the git-ignored data directory (ADR 0007)."""

from pathlib import Path


class Storage:
    def __init__(self, uploads_dir: Path):
        self.uploads_dir = uploads_dir

    def init(self) -> None:
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

    def save_pdf(self, run_id: str, document_id: str, content: bytes) -> str:
        """Store a PDF and return its path relative to the uploads directory."""
        relative = Path(run_id) / f"{document_id}.pdf"
        path = self.uploads_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return relative.as_posix()

    def read_pdf(self, stored_path: str) -> bytes:
        return (self.uploads_dir / stored_path).read_bytes()
