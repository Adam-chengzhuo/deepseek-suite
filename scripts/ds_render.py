"""Human rendering: one small function per subcommand, dispatched by name."""

from __future__ import annotations

from typing import Any, Callable


def with_header(header: str, body: str) -> str:
    """Prefix a body with its one-line header, or return the bare body."""
    return f"{header}\n\n{body}" if header else body


def numbered(items: list[str]) -> list[str]:
    """Prefix each line with its 1-based position."""
    return [f"{index}. {item}" for index, item in enumerate(items, 1)]


def render_search(result: dict[str, Any]) -> str:
    hits = [f"{item['title']}\n   {item['url']}" for item in result["results"]]
    return "\n".join([f"{result['count']} results for: {result['query']}", *numbered(hits)])


def render_fetch(result: dict[str, Any]) -> str:
    return with_header(f"{result['title']} <{result['url']}>", result["text"])


def render_ocr(result: dict[str, Any]) -> str:
    header = f"{result['file']}: {result['page_count']} pages, {result['purpose']}"
    return with_header(header, result["text"])


def render_asr(result: dict[str, Any]) -> str:
    return str(result.get("text") or "")


def render_tts(result: dict[str, Any]) -> str:
    return f"{result['path']} ({result['bytes']} bytes, {result['format']}, {result['voice_id']})"


def render_balance(result: dict[str, Any]) -> str:
    wallets = [
        f"{e['currency']}: total {e['total']} (granted {e['granted']}, topped up {e['topped_up']})"
        for e in result["balances"]
    ]
    return "\n".join([f"available: {'yes' if result['is_available'] else 'no'}", *wallets])


RENDERERS: dict[str, Callable[[dict[str, Any]], str]] = {
    "search": render_search,
    "fetch": render_fetch,
    "ocr": render_ocr,
    "asr": render_asr,
    "tts": render_tts,
    "balance": render_balance,
}


def render(command: str, result: dict[str, Any]) -> str:
    """Short human rendering of one command's normalized result."""
    return RENDERERS[command](result)
