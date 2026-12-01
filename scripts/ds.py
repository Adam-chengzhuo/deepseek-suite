#!/usr/bin/env python3
"""Call DeepSeek's hosted tools from the command line.

Standard library only, Python 3.9 and newer, no install step. Every subcommand
documents itself: `python3 scripts/ds.py <command> --help`.

Environment:
    DEEPSEEK_API_KEY   required; sent as a bearer token and never printed
    DEEPSEEK_BASE_URL  API root, default https://api.deepseek.com
    DEEPSEEK_OUT_DIR   where generated audio is written

Modules: ds_http (transport, retries), ds_multipart (multipart bodies), ds_api
(the six commands), ds_render (human rendering), ds_errors (exit codes). Exit
codes: 0 ok, 2 API or network error, 3 missing key, 64 bad usage.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable

# The skill runs as a plain script, so the sibling modules are not importable
# until their directory is on the path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ds_api import (  # noqa: E402
    DEFAULT_SEARCH_COUNT,
    OCR_PURPOSES,
    cmd_asr,
    cmd_balance,
    cmd_fetch,
    cmd_ocr,
    cmd_search,
    cmd_tts,
)
from ds_errors import EXIT_OK, EXIT_USAGE, CliError  # noqa: E402
from ds_http import setup_stdio  # noqa: E402
from ds_render import render  # noqa: E402


class Parser(argparse.ArgumentParser):
    """argparse that exits 64 (EX_USAGE) on bad usage, as Agent Skills expect."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


def build_parser() -> Parser:
    parser = Parser(
        prog="ds.py", description="Call DeepSeek's hosted tools. Needs DEEPSEEK_API_KEY."
    )
    common = Parser(add_help=False)
    common.add_argument("--json", action="store_true", help="print one JSON object instead of text")
    common.add_argument(
        "--out-dir", metavar="DIR", help="output directory (default: $DEEPSEEK_OUT_DIR or ./out)"
    )
    common.add_argument(
        "--base-url", metavar="URL", help="API root (default: https://api.deepseek.com)"
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    def command(name: str, summary: str, func: Callable[..., dict[str, Any]]) -> Parser:
        sub_parser = sub.add_parser(name, parents=[common], help=summary, description=summary)
        sub_parser.set_defaults(func=func)
        return sub_parser

    search = command("search", "Web search (DeepSeek search API).", cmd_search)
    search.add_argument("query", help='supports site:, OR, -site:, lang:, after:, before:, "exact"')
    search.add_argument(
        "--count", type=int, default=DEFAULT_SEARCH_COUNT, help="results to return, 1-50"
    )
    search.add_argument("--need-content", action="store_true", help="include page text per result")
    search.add_argument("--ori-question", help="the original user question; improves ranking")
    search.add_argument("--localization", help="locale hint such as en-us or zh-cn")

    fetch = command("fetch", "Fetch one URL and return its Markdown text.", cmd_fetch)
    fetch.add_argument("url")

    ocr = command("ocr", "Recognize text in a PDF, Office file or image.", cmd_ocr)
    ocr.add_argument("file")
    ocr.add_argument(
        "--purpose",
        choices=OCR_PURPOSES,
        default="text_recognition",
        help="page layout or plain text",
    )

    asr = command("asr", "Transcribe audio (16-bit PCM WAV or Ogg Opus).", cmd_asr)
    asr.add_argument("file")

    tts = command("tts", "Synthesize speech from text.", cmd_tts)
    tts.add_argument("text")
    tts.add_argument(
        "--voice",
        choices=("stella", "tide"),
        default="stella",
        help="stella is female, tide is male",
    )
    tts.add_argument("--format", choices=("wav", "pcm"), default="wav")
    tts.add_argument(
        "--output", metavar="PATH", help="audio path (default: <out-dir>/tts-<timestamp>.<format>)"
    )
    tts.add_argument(
        "--no-filter-markdown",
        action="store_true",
        help="speak Markdown markers instead of stripping",
    )

    command("balance", "Show the account balance (free endpoint).", cmd_balance)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, run one command, print the result or one error line."""
    setup_stdio()
    args = build_parser().parse_args(argv)
    try:
        result = args.func(args)
    except CliError as exc:
        print(exc.message(), file=sys.stderr)
        return exc.exit_code
    print(json.dumps(result, ensure_ascii=False) if args.json else render(args.command, result))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
