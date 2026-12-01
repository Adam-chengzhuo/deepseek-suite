"""One `cmd_<name>(args) -> dict` per subcommand.

Each function parses nothing, calls one endpoint, and returns the response as a
plain dict: no truncation, no reshaping beyond the fields documented in
references/. Transport and retries live in ds_http, human rendering in
ds_render.
"""

from __future__ import annotations

import argparse
import os
import time
from pathlib import Path
from typing import Any

from ds_errors import ApiError, UsageError
from ds_http import RETRY_STATUSES, api_json, as_json, send
from ds_multipart import file_part

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SEARCH_COUNT = 10
OCR_PURPOSES = ("text_recognition", "rich_layout_recognition")
SEARCH_FIELDS = (
    "title",
    "url",
    "site_name",
    "date",
    "snippet",
    "summary",
    "content",
    "authority",
    "rerank_score",
)
BALANCE_FIELDS = {
    "currency": "currency",
    "total": "total_balance",
    "granted": "granted_balance",
    "topped_up": "topped_up_balance",
}
STAMP = "%Y%m%d-%H%M%S"

# Server timeouts in seconds; the connect timeout lives in ds_http.
TIMEOUTS = {
    "asr": 600,
    "tts": 600,
    "ocr": 300,
    "search": 120,
    "fetch": 120,
    "balance": 60,
}


def defined(**values: Any) -> dict[str, Any]:
    """Drop the options a caller left unset, so request payloads stay minimal."""
    return {key: value for key, value in values.items() if value is not None}


def existing_file(raw: str) -> Path:
    """Resolve a local path or fail as bad usage."""
    path = Path(raw).expanduser()
    if not path.is_file():
        raise UsageError(f"file not found: {raw}")
    return path


def output_dir(args: argparse.Namespace) -> Path:
    """--out-dir, then DEEPSEEK_OUT_DIR, then ./out beside the skill."""
    raw = args.out_dir or os.environ.get("DEEPSEEK_OUT_DIR")
    return Path(raw).expanduser() if raw else SKILL_DIR / "out"


def cmd_search(args: argparse.Namespace) -> dict[str, Any]:
    """DeepSeek search; every result keeps its full page content when asked for."""
    payload = defined(
        query=args.query,
        count=args.count,
        need_content=args.need_content,
        ori_question=args.ori_question,
        localization=args.localization,
    )
    body = api_json(
        args,
        "POST",
        "/v1/tools/search",
        timeout=TIMEOUTS["search"],
        payload=payload,
        retry=RETRY_STATUSES,
    )
    results = [{key: item.get(key) for key in SEARCH_FIELDS} for item in body.get("results") or []]
    return {"query": args.query, "count": len(results), "results": results}


def cmd_fetch(args: argparse.Namespace) -> dict[str, Any]:
    """Fetch one URL and return its Markdown text."""
    body = api_json(
        args,
        "POST",
        "/v1/tools/fetch",
        timeout=TIMEOUTS["fetch"],
        payload={"url": args.url},
        retry=RETRY_STATUSES,
    )
    return {"url": args.url, "title": body.get("title") or "", "text": body.get("content") or ""}


def cmd_ocr(args: argparse.Namespace) -> dict[str, Any]:
    """Recognize text page by page and return the pages plus the joined text."""
    path = existing_file(args.file)
    parts = [{"name": "purpose", "value": args.purpose}, file_part(path)]
    body = api_json(
        args, "POST", "/v1/tools/ocr", timeout=TIMEOUTS["ocr"], parts=parts, retry=RETRY_STATUSES
    )
    pages = body.get("pages") or []
    return {
        "file": path.name,
        "purpose": body.get("purpose") or args.purpose,
        "page_count": body.get("page_count") or len(pages),
        "pages": pages,
        "text": "\n\n".join(page.get("text") or "" for page in pages),
    }


def cmd_asr(args: argparse.Namespace) -> dict[str, Any]:
    """Transcribe audio to text."""
    path = existing_file(args.file)
    body = api_json(
        args,
        "POST",
        "/v1/tools/asr",
        timeout=TIMEOUTS["asr"],
        parts=[file_part(path)],
        retry=RETRY_STATUSES,
    )
    return {"file": path.name, **body}


def cmd_tts(args: argparse.Namespace) -> dict[str, Any]:
    """Synthesize speech; this endpoint answers with audio bytes, not JSON."""
    payload = {
        "text": args.text,
        "voice_id": args.voice,
        "format": args.format,
        "filter_markdown": not args.no_filter_markdown,
    }
    headers, body = send(args, "POST", "/v1/tools/tts", timeout=TIMEOUTS["tts"], payload=payload)
    if "json" in headers.get("content-type", "").lower():
        as_json(body)  # an error document raises here; any other JSON body is unexpected
        raise ApiError(f"unexpected JSON body from the speech endpoint: {body[:200]!r}")
    name = f"tts-{time.strftime(STAMP)}.{args.format}"
    target = Path(args.output).expanduser() if args.output else output_dir(args) / name
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
    except OSError as exc:
        # A disk or permission problem is an I/O failure: one line, exit code 2.
        detail = " ".join(str(exc).split())
        raise ApiError(f"cannot write audio to {target}: {detail}") from exc
    return {"path": str(target), "bytes": len(body), "format": args.format, "voice_id": args.voice}


def cmd_balance(args: argparse.Namespace) -> dict[str, Any]:
    """Show the account balance (free endpoint)."""
    body = api_json(args, "GET", "/user/balance", timeout=TIMEOUTS["balance"], retry=RETRY_STATUSES)
    wallets = [
        {key: info.get(raw) for key, raw in BALANCE_FIELDS.items()}
        for info in body.get("balance_infos") or []
    ]
    return {"is_available": body.get("is_available"), "balances": wallets}
