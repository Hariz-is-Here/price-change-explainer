"""Command line.

    python -m pce                      start the app (same as the desktop shortcut)
    python -m pce clean   --exports <folder> --company <folder> [--out <folder>]
    python -m pce compare --exports <folder> --company <folder> [--product 200001 ...] [--out <folder>]

The folders can also come from the EXPORTS_DIR and COMPANY_FILES_DIR settings.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from pce import launcher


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


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0].startswith("-"):
        launcher.main(argv)  # no command: start the app
        return 0

    parser = argparse.ArgumentParser(prog="python -m pce")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text, out in (("clean", "read and check all source files, write the clean tables", "out/clean"),
                                 ("compare", "compare this year's SAP costing with last year's BOM", "out/compare")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--exports", default=os.environ.get("EXPORTS_DIR"),
                             help="folder with the SAP export files")
        command.add_argument("--company", default=os.environ.get("COMPANY_FILES_DIR"),
                             help="folder with the company's Excel files")
        command.add_argument("--out", default=out, help=f"where to write the results (default {out})")
        if name == "compare":
            command.add_argument("--product", nargs="+", help="only these products (default: all)")
    args = parser.parse_args(argv)
    return _clean(args) if args.command == "clean" else _compare(args)
