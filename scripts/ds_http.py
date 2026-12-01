"""Transport layer: API root, auth header, retries, error mapping.

Standard library only. `http_request` is the single seam tests replace to stay
offline.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any

from ds_errors import ApiError, MissingKeyError
from ds_multipart import encode_multipart

DEFAULT_BASE_URL = "https://api.deepseek.com"
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
RETRY_ATTEMPTS, RETRY_BACKOFF = 2, 1.0
RETRY_MAX_WAIT = 60.0


def setup_stdio() -> None:
    """Force UTF-8 consoles; Windows would otherwise mangle non-ASCII text."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        try:
            if reconfigure is not None:
                reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def api_key() -> str:
    """Return the key from the environment, or fail with exit code 3."""
    key = (os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    if not key:
        raise MissingKeyError("DeepSeek API key missing: set DEEPSEEK_API_KEY")
    return key


def api_root(args: argparse.Namespace) -> str:
    """--base-url, then the environment, then the public default."""
    return (args.base_url or os.environ.get("DEEPSEEK_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")


def describe_error(error: dict[str, Any]) -> str:
    """`type: message` for one API error object, keeping the server's wording."""
    label = error.get("type") or error.get("code")
    message = error.get("message") or json.dumps(error, ensure_ascii=False)
    return f"{label}: {message}" if label else str(message)


def describe_failure(status: int, body: bytes) -> str:
    """One line for a failed response, e.g. `HTTP 402 insufficient_balance: top up`."""
    text = body.decode("utf-8", "replace").strip()
    try:
        parsed = json.loads(text)
    except ValueError:
        return f"HTTP {status}: {text[:500]}"
    error = parsed.get("error") if isinstance(parsed, dict) else None
    return (
        f"HTTP {status} {describe_error(error)}"
        if isinstance(error, dict)
        else f"HTTP {status}: {text[:500]}"
    )


def lower_headers(headers: Any) -> dict[str, str]:
    """Header mapping with lower-cased names, empty when the server sent none."""
    return {str(k).lower(): v for k, v in (headers or {}).items()}


def retry_after_seconds(headers: dict[str, str]) -> float | None:
    """The delta-seconds form of Retry-After, or None when absent or unparseable.

    The HTTP-date form is deliberately ignored: the caller falls back to the
    exponential backoff instead.
    """
    try:
        return max(float((headers.get("retry-after") or "").strip()), 0.0)
    except ValueError:
        return None


def http_request(
    method: str, url: str, headers: dict[str, str], data: bytes | None, timeout: float
) -> tuple[dict[str, str], bytes]:
    """One HTTP round trip: lower-cased headers plus the raw body.

    Raises ApiError for HTTP and network failures.
    """
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return lower_headers(response.headers), response.read()
    except urllib.error.HTTPError as exc:
        failed = lower_headers(exc.headers)
        raise ApiError(
            describe_failure(exc.code, exc.read()), exc.code, retry_after_seconds(failed)
        ) from exc
    except (urllib.error.URLError, OSError) as exc:
        raise ApiError(f"network error calling {url}: {exc}") from exc


def send(
    args: argparse.Namespace,
    method: str,
    path: str,
    *,
    timeout: float,
    payload: dict[str, Any] | None = None,
    parts: list[dict[str, Any]] | None = None,
    retry: frozenset[int] = frozenset(),
) -> tuple[dict[str, str], bytes]:
    """Call the API with a JSON payload, multipart parts, or neither.

    Retries only the statuses the caller marked idempotent: every command is a
    stateless tool call except `tts`, which passes no retry set.
    """
    data: bytes | None = None
    content_type: str | None = None
    if parts is not None:
        data, content_type = encode_multipart(parts)
    elif payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        content_type = "application/json"
    url = api_root(args) + path
    headers = {"Authorization": f"Bearer {api_key()}", "Accept": "application/json, */*"}
    if content_type:
        headers["Content-Type"] = content_type
    attempt = 0
    while True:
        try:
            return http_request(method, url, headers, data, timeout)
        except ApiError as exc:
            if exc.status in retry and attempt < RETRY_ATTEMPTS:
                attempt += 1
                # The exponential backoff is the floor; a delta-seconds
                # Retry-After raises the wait, capped at RETRY_MAX_WAIT.
                wait = RETRY_BACKOFF * 2 ** (attempt - 1)
                if exc.retry_after is not None:
                    wait = max(wait, min(exc.retry_after, RETRY_MAX_WAIT))
                time.sleep(wait)
                continue
            raise


def as_json(body: bytes) -> dict[str, Any]:
    """Decode a JSON object, turning an error document into ApiError."""
    try:
        parsed = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        raise ApiError(f"non-JSON response: {body[:300]!r}") from None
    if not isinstance(parsed, dict):
        raise ApiError(f"unexpected JSON payload: {str(parsed)[:300]}")
    error = parsed.get("error")
    if isinstance(error, dict):
        raise ApiError(describe_error(error))
    return parsed


def api_json(args: argparse.Namespace, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    """Send a request and decode its JSON object."""
    return as_json(send(args, method, path, **kwargs)[1])
