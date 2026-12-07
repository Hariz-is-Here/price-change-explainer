"""Command line.

    python -m pce                      start the app (same as the desktop shortcut)
    python -m pce clean --exports <folder> --company <folder> [--out <folder>]

The folders can also come from the EXPORTS_DIR and COMPANY_FILES_DIR settings.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from pce import launcher


def _clean(args: argparse.Namespace) -> int:
    from pce.clean import load, summary, write_clean_files

    if not args.exports or not args.company:
        print("Give both folders: --exports <folder> --company <folder> "
              "(or set EXPORTS_DIR and COMPANY_FILES_DIR).", file=sys.stderr)
        return 2
    data = load(Path(args.exports), Path(args.company))
    written = write_clean_files(data, Path(args.out))
    print(summary(data))
    print(f"\nClean tables and the data quality report: {Path(args.out).resolve()} ({len(written)} files)")
    return 1 if any(i.severity == "error" for i in data.issues) else 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0].startswith("-"):
        launcher.main(argv)  # no command: start the app
        return 0

    parser = argparse.ArgumentParser(prog="python -m pce")
    commands = parser.add_subparsers(dest="command", required=True)
    clean = commands.add_parser("clean", help="read and check all source files, write the clean tables")
    clean.add_argument("--exports", default=os.environ.get("EXPORTS_DIR"), help="folder with the SAP export files")
    clean.add_argument("--company", default=os.environ.get("COMPANY_FILES_DIR"),
                       help="folder with the company's Excel files")
    clean.add_argument("--out", default="out/clean", help="where to write the clean tables (default out/clean)")
    args = parser.parse_args(argv)
    return _clean(args)
