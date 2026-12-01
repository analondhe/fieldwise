"""Markdown reports for one eval result and for comparing several."""

from typing import Any


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def _usd(x: float | None) -> str:
    return "unknown" if x is None else f"${x:.4f}"


def _setup(meta: dict[str, Any]) -> str:
    effort = meta.get("reasoning_effort")
    return meta["model"] + (f" (reasoning: {effort})" if effort else "")


def render(result: dict[str, Any]) -> str:
    meta, s = result["meta"], result["summary"]
    lines = [
        f"# Eval: {_setup(meta)}",
        "",
        f"{meta['created_at']} · provider `{meta['provider']}` · commit `{meta['git_commit']}`"
        + (f" · {meta['label']}" if meta.get("label") else ""),
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Documents (failed) | {s['documents']} ({s['failed_documents']}) |",
        f"| Values scored | {s['values']} |",
        f"| Accuracy, strict | {_pct(s['accuracy_strict'])} |",
        f"| Accuracy, fuzzy (text ≥ 90% similar) | {_pct(s['accuracy_fuzzy'])} |",
        f"| Wrong values | {s['wrong']} |",
        f"| Caught by the checks (not `verified`) | {s['caught']} ({_pct(s['catch_rate'])}) |",
        f"| **Confident-wrong** (wrong but `verified`) | **{s['confident_wrong']}** |",
        f"| `verified` values that are right | {_pct(s['verified_precision'])} |",
        f"| Statuses | {', '.join(f'{k} {v}' for k, v in sorted(s['statuses'].items()))} |",
        f"| Cost, total / per document | {_usd(s['cost_usd'])}"
        f" / {_usd(s['cost_per_document_usd'])} |",
        f"| Latency, mean / max | {s['latency_mean_s']} s / {s['latency_max_s']} s |",
        "",
        "## Documents",
        "",
        "| Document | State | Strict | Fuzzy | Confident-wrong | Retried | Cost | Latency |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for d in result["documents"]:
        lines.append(
            f"| {d['id']} | {d['state']} | {d['correct_strict']}/{d['scored']} | "
            f"{d['correct_fuzzy']}/{d['scored']} | {d['confident_wrong']} | "
            f"{len(d['retried_fields'])} | {_usd(d['usage']['cost_usd'])} | {d['latency_s']} s |"
        )
    failed = [d for d in result["documents"] if d["state"] == "failed"]
    if failed:
        lines += ["", "Failed documents:", ""]
        lines += [f"- {d['id']}: {d['error']}" for d in failed]

    lines += ["", "## Worst fields", ""]
    if not s["worst_fields"]:
        lines.append("No wrong values.")
    else:
        lines += ["| Field | Wrong | Confident-wrong |", "|---|---|---|"]
        lines += [
            f"| {w['field']} | {w['wrong']}/{w['scored']} | {w['confident_wrong']} |"
            for w in s["worst_fields"]
        ]

    lines += ["", "## Wrong values", ""]
    wrong = [(d["id"], v) for d in result["documents"] for v in d["values"] if not v["fuzzy"]]
    if not wrong:
        lines.append("None.")
    else:
        lines += ["| Document | Field | Expected | Got | Status |", "|---|---|---|---|---|"]
        for doc_id, v in wrong:
            where = v["field"] + (f" [row {v['row'] + 1}]" if v["row"] is not None else "")
            lines.append(
                f"| {doc_id} | {where} | {_cell(v['expected'])} | {_cell(v['got'])} | "
                f"{v['status']} |"
            )
    return "\n".join(lines) + "\n"


def _cell(value: Any) -> str:
    text = "∅" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def render_comparison(results: list[dict[str, Any]]) -> str:
    rows = [
        ("Accuracy, strict", lambda s: _pct(s["accuracy_strict"])),
        ("Accuracy, fuzzy", lambda s: _pct(s["accuracy_fuzzy"])),
        ("Wrong values", lambda s: str(s["wrong"])),
        ("Catch rate", lambda s: _pct(s["catch_rate"])),
        ("Confident-wrong", lambda s: str(s["confident_wrong"])),
        ("`verified` that are right", lambda s: _pct(s["verified_precision"])),
        ("Failed documents", lambda s: str(s["failed_documents"])),
        ("Cost per document", lambda s: _usd(s["cost_per_document_usd"])),
        ("Latency, mean", lambda s: f"{s['latency_mean_s']} s"),
    ]
    header = "| Metric | " + " | ".join(_setup(r["meta"]) for r in results) + " |"
    lines = [header, "|---|" + "---|" * len(results)]
    for name, get in rows:
        lines.append(f"| {name} | " + " | ".join(get(r["summary"]) for r in results) + " |")
    return "\n".join(lines) + "\n"
