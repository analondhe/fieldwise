import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from fieldwise.checks import Status
from fieldwise.config import Settings
from fieldwise.db import Database, RunSnapshot, new_id, now
from fieldwise.errors import ApiError
from fieldwise.exports import ExportFormat, build_export
from fieldwise.fields import parse_field_definitions
from fieldwise.pdf import UnreadablePdf, page_count
from fieldwise.review import ResultsPatch, plan_changes, state_error
from fieldwise.storage import Storage
from fieldwise.worker import Worker

router = APIRouter()

RESULTS_READY_STATES = ("ready_for_review", "confirmed")


def _deps(request: Request) -> tuple[Settings, Database, Storage, Worker]:
    s = request.app.state
    return s.settings, s.db, s.storage, s.worker


def _snapshot(db: Database, run_id: str) -> RunSnapshot:
    snapshot = db.snapshot(run_id)
    if snapshot is None:
        raise ApiError(404, "run_not_found", f"No run with ID {run_id!r}.")
    return snapshot


def _document_usage(d: Any) -> dict[str, Any]:
    """What one document's model calls used and cost (ADR 0023); null until it is done."""
    return {
        "model": d["model"],
        "input_tokens": d["input_tokens"],
        "output_tokens": d["output_tokens"],
        "cost_usd": d["cost_usd"],
    }


def _run_usage(documents: list[Any]) -> dict[str, Any]:
    """Totals over finished documents. Cost is null if any of them has an unknown cost;
    failed documents count nothing (what a failed call cost is not reported)."""
    done = [d for d in documents if d["state"] == "done"]
    costs = [d["cost_usd"] for d in done]
    return {
        "input_tokens": sum(d["input_tokens"] or 0 for d in done),
        "output_tokens": sum(d["output_tokens"] or 0 for d in done),
        "cost_usd": None if None in costs else sum(costs),
    }


def _run_view(snapshot: RunSnapshot) -> dict[str, Any]:
    run, documents = snapshot.run, snapshot.documents
    return {
        "id": run["id"],
        "state": run["state"],
        "created_at": run["created_at"],
        "updated_at": run["updated_at"],
        "confirmed_at": run["confirmed_at"],
        "progress": {
            "total": len(documents),
            "completed": sum(1 for d in documents if d["state"] in ("done", "failed")),
            "failed": sum(1 for d in documents if d["state"] == "failed"),
        },
        "usage": _run_usage(documents),
        "fields": [
            {**f.model_dump(mode="json"), "included": snapshot.included[f.name]}
            for f in snapshot.fields
        ],
        "documents": [
            {
                "id": d["id"],
                "filename": d["filename"],
                "page_count": d["page_count"],
                "state": d["state"],
                "error": d["error"],
                "usage": _document_usage(d),
            }
            for d in documents
        ],
    }


def _values_view(snapshot: RunSnapshot, document_id: str) -> dict[str, Any]:
    """Exactly one entry per defined field, in definition order."""
    stored = snapshot.values.get(document_id, {})
    view: dict[str, Any] = {}
    for f in snapshot.fields:
        row = stored.get(f.name)
        view[f.name] = {
            "value": json.loads(row["value_json"]) if row else None,
            "status": row["status"] if row else Status.MISSING.value,
            "status_detail": row["status_detail"] if row else None,
            "retried": bool(row["retried"]) if row else False,
            "edited": bool(row["edited"]) if row else False,
            "original_value": json.loads(row["original_value_json"]) if row else None,
            "page": row["page"] if row else None,
            "original_page": row["original_page"] if row else None,
            "source_text": row["source_text"] if row else None,
        }
    return view


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _file_problem(name: str, content: bytes, max_bytes: int) -> int | tuple[str, str]:
    """The page count of a usable PDF, or (error code, message)."""
    if len(content) > max_bytes:
        return "file_too_large", f"{name} is larger than {max_bytes // (1024 * 1024)} MB."
    if not content.startswith(b"%PDF-"):
        return "non_pdf_file", f"{name} is not a PDF."
    try:
        return page_count(content)
    except UnreadablePdf as exc:
        return "unreadable_pdf", f"{name} could not be read ({exc})."


@router.get("/v1/runs")
def list_runs(request: Request, limit: int = 100) -> dict[str, Any]:
    """Past runs, newest first, with progress."""
    _, db, _, _ = _deps(request)
    return {"runs": db.list_runs(min(max(limit, 1), 500))}


@router.delete("/v1/runs/{run_id}", status_code=204)
def delete_run(request: Request, run_id: str) -> Response:
    """Delete a run: its database rows, uploaded PDFs, and exports."""
    _, db, storage, _ = _deps(request)
    outcome = db.delete_run(run_id)
    if outcome == "not_found":
        raise ApiError(404, "run_not_found", f"No run with ID {run_id!r}.")
    if outcome == "in_progress":
        raise ApiError(
            409,
            "run_in_progress",
            "The run is being processed; delete it once it is ready_for_review.",
        )
    storage.delete_run(run_id)
    return Response(status_code=204)


@router.post("/v1/runs", status_code=202)
async def create_run(
    request: Request,
    files: Annotated[list[UploadFile] | None, File(description="PDF files")] = None,
    fields: Annotated[str | None, Form(description="JSON array of field definitions")] = None,
) -> dict[str, Any]:
    """Create a run from PDFs and field definitions. Processing starts in the background."""
    settings, db, storage, worker = _deps(request)
    if settings.demo:
        raise ApiError(
            403,
            "demo_mode",
            "Uploads are turned off in the demo. Start a run on a sample with POST /v1/demo/runs,"
            " or run Fieldwise yourself to use your own PDFs.",
        )
    definitions = parse_field_definitions(fields)

    files = [f for f in (files or []) if f.filename]
    if not files:
        raise ApiError(422, "no_files", "Upload at least one PDF in `files`.")
    if len(files) > settings.max_files_per_run:
        raise ApiError(
            422,
            "too_many_files",
            f"At most {settings.max_files_per_run} PDF(s) per run; got {len(files)}.",
        )

    # Check every file before creating anything, and report all problems at once: the
    # whole upload is rejected so a run never starts with some files silently missing.
    uploads: list[tuple[str, bytes, int]] = []
    problems: list[dict[str, Any]] = []
    for index, upload in enumerate(files):
        content = await upload.read()
        name = upload.filename or "document.pdf"
        problem = _file_problem(name, content, settings.max_file_bytes)
        if isinstance(problem, int):
            uploads.append((name, content, problem))
        else:
            code, message = problem
            problems.append({"index": index, "filename": name, "code": code, "message": message})
    if problems:
        summary = "; ".join(p["message"] for p in problems)
        count = f"{len(problems)} file{'s' if len(problems) > 1 else ''}"
        raise ApiError(
            422,
            problems[0]["code"],
            f"{count} can't be used, so nothing was uploaded: {summary}",
            problems,
        )

    run_id = new_id("run")
    documents = []
    for name, content, pages in uploads:
        document_id = new_id("doc")
        documents.append(
            {
                "id": document_id,
                "filename": name,
                "stored_path": storage.save_pdf(run_id, document_id, content),
                "page_count": pages,
            }
        )
    db.create_run(run_id, definitions, documents)
    view = _run_view(_snapshot(db, run_id))  # read before the worker can pick the run up
    worker.enqueue(run_id)
    return view


@router.get("/v1/runs/{run_id}")
def get_run(request: Request, run_id: str) -> dict[str, Any]:
    """Run state, progress, and per-document states. Poll this until `ready_for_review`."""
    _, db, _, _ = _deps(request)
    return _run_view(_snapshot(db, run_id))


def _results_view(snapshot: RunSnapshot) -> dict[str, Any]:
    state = snapshot.run["state"]
    if state not in RESULTS_READY_STATES:
        raise ApiError(
            409,
            "run_not_ready",
            f"Run is {state}; results are available once it is ready_for_review.",
        )
    return {
        "run_id": snapshot.run["id"],
        "state": state,
        "fields": [f.name for f in snapshot.fields],
        "field_selection": dict(snapshot.included),
        "usage": _run_usage(snapshot.documents),
        "documents": [
            {
                "id": d["id"],
                "filename": d["filename"],
                "state": d["state"],
                "error": d["error"],
                "usage": _document_usage(d),
                "values": _values_view(snapshot, d["id"]) if d["state"] == "done" else None,
            }
            for d in snapshot.documents
        ],
    }


@router.get("/v1/runs/{run_id}/results")
def get_results(request: Request, run_id: str) -> dict[str, Any]:
    """Per document, one entry per defined field: value, status, lineage, review flags."""
    _, db, _, _ = _deps(request)
    return _results_view(_snapshot(db, run_id))


@router.patch("/v1/runs/{run_id}/results")
def review_results(request: Request, run_id: str, patch: ResultsPatch) -> dict[str, Any]:
    """Apply reviewer edits, reverts, and field selection (ADR 0020). All or nothing."""
    _, db, _, _ = _deps(request)
    snapshot = _snapshot(db, run_id)
    if snapshot.run["state"] != "ready_for_review":
        raise state_error(snapshot.run["state"])
    changes, selection = plan_changes(snapshot, patch)
    outcome = db.apply_review(run_id, changes, selection)
    if outcome == "missing":
        raise ApiError(404, "run_not_found", f"No run with ID {run_id!r}.")
    if outcome != "ok":
        raise state_error(outcome)
    return _results_view(_snapshot(db, run_id))


@router.post("/v1/runs/{run_id}/confirm")
def confirm_run(request: Request, run_id: str) -> dict[str, Any]:
    """Freeze the run for export. Flagged values may be confirmed; lineage records them."""
    _, db, _, _ = _deps(request)
    outcome = db.confirm_run(run_id)
    if outcome == "missing":
        raise ApiError(404, "run_not_found", f"No run with ID {run_id!r}.")
    if outcome == "no_fields":
        raise ApiError(
            422, "no_fields_selected", "Include at least one field before confirming the run."
        )
    if outcome == "confirmed":
        raise ApiError(409, "run_already_confirmed", "The run is already confirmed.")
    if outcome != "ok":
        raise state_error(outcome)
    return _run_view(_snapshot(db, run_id))


@router.get("/v1/runs/{run_id}/edits")
def list_edits(request: Request, run_id: str) -> dict[str, Any]:
    """Every reviewer edit and revert, oldest first: (field, model value, corrected value)."""
    _, db, _, _ = _deps(request)
    _snapshot(db, run_id)
    return {
        "edits": [
            {
                "document_id": e["document_id"],
                "filename": e["filename"],
                "field": e["field_name"],
                "model_value": json.loads(e["model_value_json"]),
                "input": json.loads(e["input_json"]) if e["input_json"] is not None else None,
                "corrected_value": json.loads(e["corrected_value_json"]),
                "status": e["status"],
                "reverted": bool(e["reverted"]),
                "created_at": e["created_at"],
            }
            for e in db.list_edits(run_id)
        ]
    }


_EXPORT_MEDIA_TYPES = {
    ExportFormat.JSON: "application/json",
    ExportFormat.CSV: "application/zip",
    ExportFormat.PARQUET: "application/zip",
}


@router.get("/v1/runs/{run_id}/export")
def export_run(request: Request, run_id: str, format: str = "json") -> Response:
    """Download a confirmed run as JSON, or CSV/Parquet zips (ADR 0009, 0021).

    Built from stored values only; only fields included at confirmation are written.
    """
    _, db, storage, _ = _deps(request)
    try:
        fmt = ExportFormat(format)
    except ValueError:
        raise ApiError(
            422, "invalid_format", "format must be one of: json, csv, parquet."
        ) from None
    snapshot = _snapshot(db, run_id)
    if snapshot.run["state"] != "confirmed":
        raise ApiError(409, "run_not_confirmed", "Confirm the run before exporting it.")
    filename = (
        f"fieldwise_{run_id}.json" if fmt is ExportFormat.JSON else f"fieldwise_{run_id}_{fmt}.zip"
    )
    # A confirmed run is frozen, so a file built earlier is still correct.
    content = storage.read_export(run_id, filename)
    if content is None:
        export = build_export(snapshot, fmt, now())
        storage.save_export(run_id, export.filename, export.content)
        content = export.content
    return Response(
        content,
        media_type=_EXPORT_MEDIA_TYPES[fmt],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- demo mode (ADR 0013, 0025) ----------------------------------------------------------


class DemoRunRequest(BaseModel):
    sample: str
    fields: list[str] | None = None  # recorded fields to include; all when omitted


def _sample(request: Request, sample_id: str) -> Any:
    sample = request.app.state.samples.get(sample_id)
    if sample is None:
        raise ApiError(404, "sample_not_found", f"No demo sample with ID {sample_id!r}.")
    return sample


@router.get("/v1/demo")
def demo_info(request: Request) -> dict[str, Any]:
    """Whether the API is in demo mode, and the samples a demo run can use."""
    settings = request.app.state.settings
    samples = request.app.state.samples.values() if settings.demo else []
    return {"enabled": settings.demo, "samples": [s.view() for s in samples]}


@router.get("/v1/demo/samples/{sample_id}/pdf")
def demo_sample_pdf(request: Request, sample_id: str) -> FileResponse:
    """The sample PDF, to view in the browser."""
    if not request.app.state.settings.demo:
        raise ApiError(404, "demo_off", "The API is not in demo mode.")
    sample = _sample(request, sample_id)
    return FileResponse(
        sample.pdf_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{sample.filename}"'},
    )


@router.post("/v1/demo/runs", status_code=202)
def create_demo_run(request: Request, body: DemoRunRequest) -> dict[str, Any]:
    """Start a run on a sample PDF with some or all of its recorded fields. The model's
    recorded answers are replayed; checks, retry choice, review, and export run for real."""
    settings, db, storage, worker = _deps(request)
    if not settings.demo:
        raise ApiError(404, "demo_off", "The API is not in demo mode.")
    sample = _sample(request, body.sample)
    recorded = {f.name: f for f in sample.fields}
    names = body.fields if body.fields is not None else list(recorded)
    unknown = [n for n in names if n not in recorded]
    if unknown:
        raise ApiError(
            422,
            "unknown_demo_fields",
            "The demo can only extract this sample's recorded fields; unknown: "
            f"{', '.join(unknown)}.",
        )
    if not names:
        raise ApiError(422, "no_fields", "Choose at least one field.")

    _prune_demo_runs(settings, db, storage)
    run_id, document_id = new_id("run"), new_id("doc")
    content = sample.pdf_path.read_bytes()
    document = {
        "id": document_id,
        "filename": sample.filename,
        "stored_path": storage.save_pdf(run_id, document_id, content),
        "page_count": sample.page_count,
    }
    keep = set(names)
    db.create_run(run_id, [f for f in sample.fields if f.name in keep], [document])
    view = _run_view(_snapshot(db, run_id))
    worker.enqueue(run_id)
    return view


def _prune_demo_runs(settings: Settings, db: Database, storage: Storage) -> None:
    """Delete demo runs older than the age limit, and the oldest beyond the run limit."""
    cutoff = datetime.now(UTC) - timedelta(hours=settings.demo_run_max_age_hours)
    runs = db.list_runs(10_000)  # newest first
    for index, run in enumerate(runs):
        created = datetime.fromisoformat(run["created_at"].replace("Z", "+00:00"))
        if created < cutoff or index >= settings.demo_max_runs - 1:
            if db.delete_run(run["id"]) == "deleted":
                storage.delete_run(run["id"])
