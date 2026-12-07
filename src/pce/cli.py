"""Command line.

    python -m pce                      start the app (same as the desktop shortcut)
    python -m pce clean   --exports <folder> --company <folder> [--out <folder>]
    python -m pce compare --exports <folder> --company <folder> [--product 200001 ...] [--out <folder>]
    python -m pce explain --exports <folder> --company <folder> --product 200001 ... [--model <name>] [--no-ai]

The folders can also come from the EXPORTS_DIR and COMPANY_FILES_DIR settings, the model from
LLM_MODEL. explain needs OPENAI_API_KEY, unless --no-ai is given. Settings are read by
settings.get: an environment variable (or .env) first, then the app's settings.json.
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from functools import partial
from pathlib import Path

from pce import launcher, settings


def _folders_given(args: argparse.Namespace) -> bool:
    if args.exports and args.company:
        return True
    print("Give both folders: --exports <folder> --company <folder> "
          "(or set EXPORTS_DIR and COMPANY_FILES_DIR).", file=sys.stderr)
    return False


def _clean(args: argparse.Namespace) -> int:
    from pce.clean import load, summary, write_clean_files

    if not _folders_given(args):
        return 2
    data = load(Path(args.exports), Path(args.company))
    written = write_clean_files(data, Path(args.out))
    print(summary(data))
    print(f"\nClean tables and the data quality report: {Path(args.out).resolve()} ({len(written)} files)")
    return 1 if any(i.severity == "error" for i in data.issues) else 0


def _compare(args: argparse.Namespace) -> int:
    from pce.clean import load
    from pce.compare import compare_products
    from pce.report import text_report, write_comparison_files

    if not _folders_given(args):
        return 2
    data = load(Path(args.exports), Path(args.company))
    comparisons, skipped = compare_products(data, args.product)
    for comparison in comparisons:
        print(text_report(comparison))
        print("\n" + "=" * 100 + "\n")
    for product in skipped:
        print(f"Product {product} could not be compared (no old BOM, not in SAP, or a total is missing). "
              f"Run 'clean' to see why.")
    written = write_comparison_files(comparisons, Path(args.out))
    adds_up = sum(c.adds_up for c in comparisons)
    print(f"Compared {len(comparisons)} products. Item changes add up to the product change in {adds_up} of them.")
    print(f"Files: {Path(args.out).resolve()} ({len(written)} files)")
    return 0 if comparisons and adds_up == len(comparisons) and not skipped else 1


def _explain(args: argparse.Namespace) -> int:
    from pce import llm
    from pce.clean import load
    from pce.compare import compare_products
    from pce.explain import explain
    from pce.report import explanation_text, write_explanation_file

    if not _folders_given(args):
        return 2
    data = load(Path(args.exports), Path(args.company))
    comparisons, skipped = compare_products(data, args.product)
    model = None if args.no_ai else args.model
    ask = None if args.no_ai else partial(llm.ask_openai, api_key=settings.get("OPENAI_API_KEY"))
    total_cost = Decimal(0)
    for c in comparisons:
        result = explain(c, model, ask)
        print(explanation_text(result, c))
        print("\n" + "=" * 100 + "\n")
        write_explanation_file(result, c, Path(args.out))
        entry = llm.log_run(Path(args.log), result, model)
        total_cost += Decimal(entry["cost_usd"] or 0)
    for product in skipped:
        print(f"Product {product} could not be compared, so it has no answer. Run 'clean' to see why.")
    print(f"Answered {len(comparisons)} products. AI cost about {total_cost} USD. "
          f"Answers: {Path(args.out).resolve()}  Run log: {Path(args.log).resolve()}")
    return 0 if comparisons and not skipped else 1


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0].startswith("-"):
        launcher.main(argv)
        return 0

    parser = argparse.ArgumentParser(prog="python -m pce")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text, out in (("clean", "read and check all source files, write the clean tables", "out/clean"),
                                 ("compare", "compare this year's SAP costing with last year's BOM", "out/compare"),
                                 ("explain", "explain each product's change, with the AI", "out/explain")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--exports", default=settings.get("EXPORTS_DIR"),
                             help="folder with the SAP export files")
        command.add_argument("--company", default=settings.get("COMPANY_FILES_DIR"),
                             help="folder with the company's Excel files")
        command.add_argument("--out", default=out, help=f"where to write the results (default {out})")
        if name == "compare":
            command.add_argument("--product", nargs="+", help="only these products (default: all)")
        if name == "explain":
            from pce.llm import DEFAULT_MODEL

            command.add_argument("--product", nargs="+", required=True, help="the products to explain")
            command.add_argument("--model", default=settings.get("LLM_MODEL") or DEFAULT_MODEL,
                                 help=f"AI model (default LLM_MODEL, or {DEFAULT_MODEL})")
            command.add_argument("--no-ai", action="store_true", help="answer from code only, no AI service")
            command.add_argument("--log", default="logs/runs.jsonl", help="run log (default logs/runs.jsonl)")
    args = parser.parse_args(argv)
    return {"clean": _clean, "compare": _compare, "explain": _explain}[args.command](args)
