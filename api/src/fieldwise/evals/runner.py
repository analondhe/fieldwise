"""Run the golden set through the real pipeline and summarize the scores (ADR 0024).

Each document is its own run, created through the same HTTP API the app serves (in-process,
with a temporary data directory), so the eval exercises extraction, checks, and the retry
exactly as users get them. Latency is the time from upload until the run is ready.
"""

import json
import subprocess
import tempfile
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from fieldwise.app import create_app
from fieldwise.config import ModelProvider, Settings
from fieldwise.evals.golden import GoldenDocument
from fieldwise.evals.scoring import Scored, score_document
from fieldwise.model_client import ModelClient

DOCUMENT_TIMEOUT_S = 600.0
POLL_S = 0.05


def run_eval(
    documents: list[GoldenDocument],
    settings: Settings,
    model_client: ModelClient | None = None,
    label: str = "",
    progress: Callable[[str], None] = lambda _: None,
) -> dict[str, Any]:
    """Extract every golden document and score it. `model_client` is set only in tests."""
    with tempfile.TemporaryDirectory(prefix="fieldwise-eval-") as tmp:
        settings = settings.model_copy(update={"data_dir": Path(tmp)})
        app = create_app(settings, model_client=model_client)
        with TestClient(app) as client:
            results = []
            for i, doc in enumerate(documents, start=1):
                progress(f"[{i}/{len(documents)}] {doc.id} …")
                results.append(_run_document(client, doc))
                r = results[-1]
                progress(
                    f"    {r['state']}, {r['latency_s']:.1f} s, "
                    f"fuzzy {r['correct_fuzzy']}/{r['scored']}"
                )
    return {
        "meta": {
            "label": label,
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "provider": settings.model_provider.value,
            "model": settings.resolved_model,
            "reasoning_effort": (
                (settings.openrouter_reasoning_effort or "model default")
                if settings.model_provider is ModelProvider.OPENROUTER
                else None
            ),
            "git_commit": _git_commit(),
            "documents": len(documents),
        },
        "summary": summarize(results),
        "documents": results,
    }


def _run_document(client: TestClient, doc: GoldenDocument) -> dict[str, Any]:
    started = time.monotonic()
    response = client.post(
        "/v1/runs",
        data={"fields": json.dumps(doc.fields_json)},
        files=[("files", (doc.path.name, doc.path.read_bytes(), "application/pdf"))],
    )
    if not response.is_success:
        raise RuntimeError(f"{doc.id}: the API rejected the run: {response.text}")
    run_id = response.json()["id"]
    while True:
        run = client.get(f"/v1/runs/{run_id}").json()
        if run["state"] == "ready_for_review":
            break
        if time.monotonic() - started > DOCUMENT_TIMEOUT_S:
            raise RuntimeError(f"{doc.id}: timed out after {DOCUMENT_TIMEOUT_S:.0f} s")
        time.sleep(POLL_S)
    latency = time.monotonic() - started

    document = client.get(f"/v1/runs/{run_id}/results").json()["documents"][0]
    scored = score_document(doc.fields, doc.expected, document["values"])
    return {
        "id": doc.id,
        "kind": doc.kind,
        "state": document["state"],
        "error": document["error"],
        "latency_s": round(latency, 2),
        "usage": document["usage"],
        "retried_fields": sorted(
            name for name, v in (document["values"] or {}).items() if v["retried"]
        ),
        **_counts(scored),
        "values": [s.to_json() for s in scored],
    }


def _counts(scored: list[Scored]) -> dict[str, int]:
    return {
        "scored": len(scored),
        "correct_strict": sum(s.strict for s in scored),
        "correct_fuzzy": sum(s.fuzzy for s in scored),
        "wrong": sum(s.wrong for s in scored),
        "confident_wrong": sum(s.confident_wrong for s in scored),
    }


def summarize(documents: list[dict[str, Any]]) -> dict[str, Any]:
    values = [v for d in documents for v in d["values"]]
    total = len(values)
    wrong = [v for v in values if not v["fuzzy"]]
    verified = [v for v in values if v["status"] == "verified"]
    costs = [d["usage"]["cost_usd"] for d in documents]
    latencies = [d["latency_s"] for d in documents]

    by_field: dict[str, Counter] = defaultdict(Counter)
    for d in documents:
        for v in d["values"]:
            key = f"{d['id']}: {v['field']}"
            by_field[key]["scored"] += 1
            by_field[key]["wrong"] += not v["fuzzy"]
            by_field[key]["confident_wrong"] += (not v["fuzzy"]) and v["status"] == "verified"
    worst = sorted(
        ({"field": k, **c} for k, c in by_field.items() if c["wrong"]),
        key=lambda c: (-c["confident_wrong"], -c["wrong"] / c["scored"], c["field"]),
    )

    return {
        "documents": len(documents),
        "failed_documents": sum(d["state"] == "failed" for d in documents),
        "values": total,
        "accuracy_strict": _ratio(sum(v["strict"] for v in values), total),
        "accuracy_fuzzy": _ratio(total - len(wrong), total),
        "wrong": len(wrong),
        # Of the wrong values, how many the checks kept from being `verified`.
        "caught": sum(v["status"] != "verified" for v in wrong),
        "catch_rate": _ratio(sum(v["status"] != "verified" for v in wrong), len(wrong)),
        "confident_wrong": sum(v["status"] == "verified" for v in wrong),
        # Of the `verified` values, how many are right: what a reviewer can trust unread.
        "verified_precision": _ratio(sum(v["fuzzy"] for v in verified), len(verified)),
        "statuses": dict(Counter(v["status"] for v in values)),
        "cost_usd": None if None in costs else round(sum(costs), 6),
        "cost_per_document_usd": None if None in costs else round(sum(costs) / len(costs), 6),
        "latency_mean_s": round(sum(latencies) / len(latencies), 2) if latencies else None,
        "latency_max_s": max(latencies) if latencies else None,
        "worst_fields": worst[:10],
    }


def _ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None
