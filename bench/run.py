#!/usr/bin/env python3
"""Run the retrieval-fidelity bench: `python3 bench/run.py [flags]`.

Without `--live` this only lists the selected cases and the estimated spend, and
exits 0 without touching the network. With `--live` it spends real credit on
DeepSeek search and fetch. Manual run only: nothing here runs in CI.

Exit codes follow the skill: 0 ok, 2 API or network error, 3 missing key,
64 bad usage.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import runner  # noqa: E402
from ds_errors import EXIT_OK, EXIT_USAGE, CliError, UsageError  # noqa: E402
from ds_http import setup_stdio  # noqa: E402


class Parser(argparse.ArgumentParser):
    """argparse that exits 64 (EX_USAGE) on bad usage, like ds.py."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


def build_parser() -> Parser:
    parser = Parser(
        prog="bench/run.py",
        description="Score the skill's retrieval fidelity. --live spends real credit.",
    )
    parser.add_argument("--live", action="store_true", help="actually call the API and spend")
    parser.add_argument("--case", action="append", default=[], metavar="ID", help="only this case")
    parser.add_argument(
        "--tag", action="append", default=[], metavar="TAG", help="medical, physics, data"
    )
    parser.add_argument("--limit", type=int, metavar="N", help="run the first N selected cases")
    parser.add_argument(
        "--top",
        type=int,
        default=runner.DEFAULT_TOP,
        metavar="N",
        help=f"hits to score per case (default {runner.DEFAULT_TOP})",
    )
    parser.add_argument(
        "--fetch-per-case",
        type=int,
        default=runner.DEFAULT_FETCH_PER_CASE,
        metavar="N",
        help=f"pages to fetch per case (default {runner.DEFAULT_FETCH_PER_CASE})",
    )
    parser.add_argument("--json", action="store_true", help="print one JSON object on stdout")
    parser.add_argument("--report", metavar="PATH", help="also write a Markdown scorecard")
    parser.add_argument(
        "--out-dir",
        metavar="DIR",
        default=runner.DEFAULT_OUT_DIR,
        help=f"page cache directory (default {runner.DEFAULT_OUT_DIR})",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse flags, run or plan the bench, print the report or one error line."""
    try:
        setup_stdio()  # UTF-8 consoles; Chinese questions must survive
        args = build_parser().parse_args(argv)
        if args.top < 1 or args.fetch_per_case < 0:
            raise UsageError("--top must be at least 1 and --fetch-per-case not negative")
        cases = runner.select_cases(runner.load_cases(), args.case, args.tag, args.limit)
        if not args.live:
            print(runner.render_plan(cases, args.fetch_per_case))
            return EXIT_OK
        client = runner.LiveClient(count=args.top)
        report = runner.run_bench(
            cases,
            client,
            top=args.top,
            fetch_per_case=args.fetch_per_case,
            out_dir=args.out_dir,
        )
        if args.report:
            runner.write_markdown(report, args.report)
        print(json.dumps(report, ensure_ascii=False) if args.json else runner.render_text(report))
        return EXIT_OK
    except CliError as exc:
        print(exc.message(), file=sys.stderr)
        return exc.exit_code


if __name__ == "__main__":
    sys.exit(main())
