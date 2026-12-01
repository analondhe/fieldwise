"""`fieldwise-eval`: measure extraction quality on the golden set (ticket 10, ADR 0024).

    uv run fieldwise-eval run                         # the configured provider and model
    uv run fieldwise-eval run --reasoning-effort ""   # Qwen with thinking on
    uv run fieldwise-eval run --only azure_invoice,irs_w9
    uv run fieldwise-eval compare ../evals/results/A.json ../evals/results/B.json

Runs make real model calls and cost money. Results go to evals/results/ as JSON + Markdown.
"""

import argparse
import json
import logging
import re
import sys
from pathlib import Path

from fieldwise.config import ModelProvider, Settings
from fieldwise.evals.golden import load_golden
from fieldwise.evals.report import render, render_comparison
from fieldwise.evals.runner import run_eval


def _find_eval_dir() -> Path:
    for folder in [Path.cwd(), *Path.cwd().parents]:
        if (folder / "evals" / "golden.yaml").is_file():
            return folder / "evals"
    sys.exit("Could not find evals/golden.yaml in this folder or any parent; pass --golden.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="fieldwise-eval", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Extract and score the golden set (real model calls).")
    run.add_argument("--golden", type=Path, help="Golden file (default: evals/golden.yaml)")
    run.add_argument("--provider", choices=[p.value for p in ModelProvider])
    run.add_argument("--model", help="Model ID (default: the provider's default)")
    run.add_argument(
        "--reasoning-effort",
        help='OpenRouter thinking: "none" = off (default), "" = the model\'s default',
    )
    run.add_argument("--only", help="Comma-separated document IDs to run")
    run.add_argument("--label", default="", help="A note stored with the result")
    run.add_argument("--out", type=Path, help="Results folder (default: evals/results)")

    compare = sub.add_parser("compare", help="Compare saved results side by side.")
    compare.add_argument("results", nargs="+", type=Path)

    args = parser.parse_args(argv)
    if args.command == "compare":
        results = [json.loads(p.read_text()) for p in args.results]
        print(render_comparison(results), end="")
        return

    eval_dir = args.golden.parent if args.golden else _find_eval_dir()
    documents = load_golden(args.golden or eval_dir / "golden.yaml")
    if args.only:
        wanted = set(args.only.split(","))
        documents = [d for d in documents if d.id in wanted]
        if unknown := wanted - {d.id for d in documents}:
            sys.exit(f"Unknown document IDs: {', '.join(sorted(unknown))}")

    env_file = eval_dir.parent / ".env"
    settings = Settings(_env_file=env_file if env_file.is_file() else None)
    overrides: dict = {}
    if args.provider:
        overrides["model_provider"] = ModelProvider(args.provider)
    if args.model:
        overrides["model"] = args.model
    if args.reasoning_effort is not None:
        overrides["openrouter_reasoning_effort"] = args.reasoning_effort
    settings = settings.model_copy(update=overrides)

    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per poll otherwise
    result = run_eval(documents, settings, label=args.label, progress=print)

    out = args.out or eval_dir / "results"
    out.mkdir(parents=True, exist_ok=True)
    meta = result["meta"]
    effort = meta["reasoning_effort"] or ""
    slug = re.sub(r"[^A-Za-z0-9.]+", "-", f"{meta['model']}-{effort}").strip("-")
    stem = f"{meta['created_at'][:16].replace(':', '')}_{slug}"
    (out / f"{stem}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    report = render(result)
    (out / f"{stem}.md").write_text(report)
    print()
    print(report)
    print(f"Saved {out / stem}.json and .md")
