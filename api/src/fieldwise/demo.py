"""Demo mode: replay recorded model answers for sample PDFs (ADR 0013, 0025).

A recording holds what the real model answered for one sample PDF: its first answer and,
if fields were retried, its retry answer, with the tokens and cost of each call. In demo
mode the replay client returns those answers instead of calling a model, so everything
after the model call (output filter, checks, retry choice, review, confirm, export) runs
for real, and no model key is needed.

    uv run fieldwise-demo record            # re-record every sample (real model calls)
"""

import argparse
import json
import shutil
import sys
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fieldwise.fields import FieldDefinition, RuntimeSchema
from fieldwise.model_client import (
    DocumentInput,
    ModelClient,
    ModelClientError,
    RawExtraction,
    Usage,
)

# Eval documents used as demo samples: golden ID -> (title, one-line description).
SAMPLES = {
    "azure_invoice": (
        "Invoice with line items",
        "A one-page English invoice with a table of products.",
    ),
    "musterhosting_invoice": (
        "German invoice, 2 pages",
        "Line items run across both pages; the total is only on page 2.",
    ),
    "northwind_statement": (
        "Bank statement",
        "Account details and a table of transactions, money in and out.",
    ),
    "maple_court_lease": (
        "Lease summary, 2 pages",
        "Prose with dates, amounts, a yes/no field, a list, and a field that isn't there.",
    ),
    "nist_srm_2387": (
        "Certificate of analysis, 8 pages",
        "A NIST certificate (public domain): dates on page 1, a table of elements on page 4.",
    ),
}


@dataclass(frozen=True)
class Sample:
    id: str
    title: str
    description: str
    filename: str
    pdf_path: Path
    page_count: int
    fields: list[FieldDefinition]
    first: dict[str, Any]  # the model's first answer, unfiltered
    retry: dict[str, Any] | None  # its retry answer, if any field was retried
    first_usage: Usage
    retry_usage: Usage | None
    model: str
    recorded_at: str

    def view(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "filename": self.filename,
            "page_count": self.page_count,
            "fields": [f.model_dump(mode="json") for f in self.fields],
            "model": self.model,
            "recorded_at": self.recorded_at,
        }


def load_samples(demo_dir: Path) -> dict[str, Sample]:
    """Every recording in `demo_dir/recordings`, with its PDF in `demo_dir/samples`."""
    samples = {}
    for path in sorted((demo_dir / "recordings").glob("*.json")):
        data = json.loads(path.read_text())
        pdf = demo_dir / "samples" / data["filename"]
        if not pdf.is_file():
            raise FileNotFoundError(f"Demo sample PDF missing: {pdf}")
        samples[data["id"]] = Sample(
            id=data["id"],
            title=data["title"],
            description=data["description"],
            filename=data["filename"],
            pdf_path=pdf,
            page_count=data["page_count"],
            fields=[FieldDefinition.model_validate(f) for f in data["fields"]],
            first=data["first"]["output"],
            retry=data["retry"]["output"] if data.get("retry") else None,
            first_usage=Usage(**data["first"]["usage"]),
            retry_usage=Usage(**data["retry"]["usage"]) if data.get("retry") else None,
            model=data["model"],
            recorded_at=data["recorded_at"],
        )
    return samples


class ReplayModelClient:
    """Returns the recorded answer for a sample PDF; never calls a model."""

    def __init__(self, samples: Mapping[str, Sample]):
        self._by_filename = {s.filename: s for s in samples.values()}

    def extract(
        self,
        document: DocumentInput,
        schema: RuntimeSchema,
        hints: Mapping[str, str] | None = None,
    ) -> RawExtraction:
        sample = self._by_filename.get(document.filename)
        if sample is None:
            raise ModelClientError(f"No recorded run for {document.filename!r} in the demo.")
        if hints:  # the retry call (ADR 0019)
            if sample.retry is None:
                raise ModelClientError("No recorded retry for this sample.")
            output, usage = sample.retry, sample.retry_usage or Usage()
        else:
            output, usage = sample.first, sample.first_usage
        # The output filter (ADR 0006) drops any recorded fields the viewer left out.
        return RawExtraction(output=output, usage=usage, model=f"{sample.model} (recorded)")


class RecordingModelClient:
    """Wraps a real client and keeps what it answered, per file name."""

    def __init__(self, inner: ModelClient):
        self.inner = inner
        self.calls: dict[str, dict[str, Any]] = {}

    def extract(
        self,
        document: DocumentInput,
        schema: RuntimeSchema,
        hints: Mapping[str, str] | None = None,
    ) -> RawExtraction:
        raw = self.inner.extract(document, schema, hints)
        entry = {
            "output": raw.output,
            "usage": {
                "input_tokens": raw.usage.input_tokens,
                "output_tokens": raw.usage.output_tokens,
                "cost_usd": raw.usage.cost_usd,
            },
        }
        self.calls.setdefault(document.filename, {})["retry" if hints else "first"] = entry
        self.calls[document.filename]["model"] = raw.model
        return raw


def record(demo_dir: Path, golden_path: Path, only: set[str] | None = None) -> None:
    """Run the real model once on each sample and save the recordings (costs money)."""
    from fastapi.testclient import TestClient

    from fieldwise.app import build_model_client, create_app
    from fieldwise.config import Settings
    from fieldwise.evals.golden import load_golden

    golden = {d.id: d for d in load_golden(golden_path)}
    env_file = golden_path.parent.parent / ".env"
    settings = Settings(_env_file=env_file if env_file.is_file() else None)
    recorder = RecordingModelClient(build_model_client(settings))
    (demo_dir / "recordings").mkdir(parents=True, exist_ok=True)
    (demo_dir / "samples").mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="fieldwise-demo-") as tmp:
        settings = settings.model_copy(update={"data_dir": Path(tmp)})
        with TestClient(create_app(settings, model_client=recorder)) as client:
            for sample_id, (title, description) in SAMPLES.items():
                if only and sample_id not in only:
                    continue
                doc = golden[sample_id]
                print(f"Recording {sample_id} …")
                response = client.post(
                    "/v1/runs",
                    data={"fields": json.dumps(doc.fields_json)},
                    files=[("files", (doc.path.name, doc.path.read_bytes(), "application/pdf"))],
                )
                response.raise_for_status()
                run_id = response.json()["id"]
                while (run := client.get(f"/v1/runs/{run_id}").json())["state"] != (
                    "ready_for_review"
                ):
                    time.sleep(0.1)
                document = run["documents"][0]
                if document["state"] != "done":
                    sys.exit(f"{sample_id} failed: {document['error']}")
                calls = recorder.calls[doc.path.name]
                shutil.copyfile(doc.path, demo_dir / "samples" / doc.path.name)
                recording = {
                    "id": sample_id,
                    "title": title,
                    "description": description,
                    "filename": doc.path.name,
                    "page_count": document["page_count"],
                    "source": doc.source,
                    "license": doc.license,
                    "model": calls["model"],
                    "recorded_at": datetime.now(UTC).date().isoformat(),
                    "fields": doc.fields_json,
                    "first": calls["first"],
                    "retry": calls.get("retry"),
                }
                out = demo_dir / "recordings" / f"{sample_id}.json"
                out.write_text(json.dumps(recording, indent=2, ensure_ascii=False) + "\n")
                print(f"  saved {out}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="fieldwise-demo", description="Demo recordings.")
    sub = parser.add_subparsers(dest="command", required=True)
    rec = sub.add_parser("record", help="Re-record the demo samples (real model calls).")
    rec.add_argument("--only", help="Comma-separated sample IDs")
    args = parser.parse_args(argv)
    api_dir = Path(__file__).resolve().parents[2]
    record(
        api_dir / "demo",
        api_dir.parent / "evals" / "golden.yaml",
        set(args.only.split(",")) if args.only else None,
    )
