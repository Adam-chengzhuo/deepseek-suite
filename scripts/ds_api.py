"""One `cmd_<name>(args) -> dict` per subcommand.

Each function parses nothing, calls one endpoint, and returns the response as a
plain dict: no truncation, no reshaping beyond the fields documented in
references/. Transport and retries live in ds_http, human rendering in
ds_render.
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import time
from pathlib import Path
from typing import Any

from ds_errors import ApiError, UsageError
from ds_http import RETRY_STATUSES, api_json, as_json, send
from ds_multipart import file_part

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "deepseek-flash"
DEFAULT_SEARCH_COUNT = 10
CHAT_RETRY = frozenset({429})
UNPARSEABLE_DOC_SUFFIXES = {".pdf", ".doc", ".docx", ".ppt", ".pptx"}
PURPOSES = ("auto", "user_data", "text_recognition", "rich_layout_recognition")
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
TOOLS = ("deepseek_web_search", "deepseek_read_url")
BALANCE_FIELDS = {
    "currency": "currency",
    "total": "total_balance",
    "granted": "granted_balance",
    "topped_up": "topped_up_balance",
}
STAMP = "%Y%m%d-%H%M%S"

# Server timeouts in seconds; the connect timeout lives in ds_http.
TIMEOUTS = {
    "chat": 900,
    "upload": 900,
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


def image_block(raw: str) -> dict[str, Any]:
    """Inline a local image as a base64 data URL; the API validates type and size."""
    path = existing_file(raw)
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}}


def tools_for(args: argparse.Namespace) -> list[dict[str, str]]:
    """Server-side tools offered to the model, honouring the opt-outs."""
    disabled = (args.no_web_search, args.no_read_url)
    return [{"type": name} for name, off in zip(TOOLS, disabled) if not off]


def citation(source: dict[str, Any]) -> dict[str, Any]:
    """Normalize a citation or source entry; annotations nest theirs."""
    cited = source.get("url_citation") or source
    return {"title": cited.get("title"), "url": cited.get("url")}


def resolve_purpose(path: Path, requested: str) -> str:
    """`auto` means text_recognition for PDF/Office files and user_data for the rest."""
    if requested != "auto":
        return requested
    return "text_recognition" if path.suffix.lower() in UNPARSEABLE_DOC_SUFFIXES else "user_data"


def expiry_parts(hours: int | None) -> list[dict[str, str]]:
    """Optional file expiry fields; an absent value means the file never expires."""
    if not hours:
        return []
    return [
        {"name": "expires_after[anchor]", "value": "created_at"},
        {"name": "expires_after[seconds]", "value": str(hours * 3600)},
    ]


def cmd_chat(args: argparse.Namespace) -> dict[str, Any]:
    """Chat completion with thinking, web tools, images and uploaded files."""
    blocks: list[dict[str, Any]] = [{"type": "file", "file_id": fid} for fid in args.file_id]
    blocks += [image_block(raw) for raw in args.image]
    blocks += [{"type": "image_url", "image_url": {"url": url}} for url in args.image_url]
    blocks.append({"type": "text", "text": args.prompt})
    messages: list[dict[str, Any]] = [{"role": "user", "content": blocks}]
    if args.system:
        messages.insert(0, {"role": "system", "content": args.system})

    model = args.model or os.environ.get("DEEPSEEK_MODEL") or DEFAULT_MODEL
    tools = tools_for(args)
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "thinking": {"type": "disabled" if args.no_thinking else "enabled"},
        **defined(
            reasoning_effort=None if args.no_thinking else args.effort,
            tools=tools or None,
            safety_check=None if args.safety == "none" else {"level": args.safety},
            max_tokens=args.max_tokens,
        ),
    }
    body = api_json(
        args,
        "POST",
        "/chat/completions",
        timeout=TIMEOUTS["chat"],
        payload=payload,
        retry=CHAT_RETRY,
    )
    choices = body.get("choices") or []
    if not choices:
        raise ApiError("no choices in response: " + json.dumps(body, ensure_ascii=False)[:500])
    choice, message = choices[0], (choices[0].get("message") or {})
    result: dict[str, Any] = {
        "model": model,
        "finish_reason": choice.get("finish_reason"),
        "refused": choice.get("finish_reason") == "content_filter",
        "title": message.get("title"),
        "answer": message.get("content") or "",
        "citations": [citation(a) for a in message.get("annotations") or []],
        "tool_calls": [
            defined(
                kind=call.get("kind"),
                action=call.get("action"),
                status=call.get("status"),
                page=call.get("page"),
                error=call.get("error"),
                sources=[citation(s) for s in call.get("sources") or []],
            )
            for step in message.get("server_tool_calls") or []
            for call in step.get("calls") or []
        ],
        "usage": body.get("usage"),
    }
    if args.reasoning:
        result["reasoning"] = message.get("reasoning_content") or ""
    return result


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


def cmd_upload(args: argparse.Namespace) -> dict[str, Any]:
    """Upload a file for later `chat --file-id` use."""
    path = existing_file(args.file)
    purpose = resolve_purpose(path, args.purpose)
    parts: list[dict[str, Any]] = [
        {"name": "purpose", "value": purpose},
        *expiry_parts(args.expires_hours),
    ]
    parts.append(file_part(path))
    body = api_json(
        args, "POST", "/files", timeout=TIMEOUTS["upload"], parts=parts, retry=RETRY_STATUSES
    )
    return {"file": path.name, "purpose": purpose, **body}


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
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(body)
    return {"path": str(target), "bytes": len(body), "format": args.format, "voice_id": args.voice}


def cmd_balance(args: argparse.Namespace) -> dict[str, Any]:
    """Show the account balance (free endpoint)."""
    body = api_json(args, "GET", "/user/balance", timeout=TIMEOUTS["balance"], retry=RETRY_STATUSES)
    wallets = [
        {key: info.get(raw) for key, raw in BALANCE_FIELDS.items()}
        for info in body.get("balance_infos") or []
    ]
    return {"is_available": body.get("is_available"), "balances": wallets}
