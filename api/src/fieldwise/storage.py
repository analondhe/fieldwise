"""Uploaded PDFs and exports on local disk, under the git-ignored data directory (ADR 0007)."""

import shutil
from pathlib import Path


class Storage:
    def __init__(self, uploads_dir: Path, exports_dir: Path):
        self.uploads_dir = uploads_dir
        self.exports_dir = exports_dir

    def init(self) -> None:
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.exports_dir.mkdir(parents=True, exist_ok=True)

    def delete_run(self, run_id: str) -> None:
        """Remove every file belonging to a run: uploads and exports."""
        for root in (self.uploads_dir, self.exports_dir):
            shutil.rmtree(root / run_id, ignore_errors=True)

    def save_pdf(self, run_id: str, document_id: str, content: bytes) -> str:
        """Store a PDF and return its path relative to the uploads directory."""
        relative = Path(run_id) / f"{document_id}.pdf"
        path = self.uploads_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return relative.as_posix()

    def read_pdf(self, stored_path: str) -> bytes:
        return (self.uploads_dir / stored_path).read_bytes()

    def read_export(self, run_id: str, filename: str) -> bytes | None:
        path = self.exports_dir / run_id / filename
        return path.read_bytes() if path.is_file() else None

    def save_export(self, run_id: str, filename: str, content: bytes) -> None:
        path = self.exports_dir / run_id / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(content)
        tmp.replace(path)  # atomic: a reader never sees a half-written export
