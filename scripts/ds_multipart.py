"""Hand-rolled multipart/form-data encoding, so file sends need no dependencies."""

from __future__ import annotations

import mimetypes
import uuid
from pathlib import Path
from typing import Any


def encode_multipart(parts: list[dict[str, Any]]) -> tuple[bytes, str]:
    """Encode parts as a multipart/form-data body, returning (body, content type).

    A part is {"name": ...} plus either "value" (str or bytes), or
    "filename" + "content" (bytes) + optional "type" for a file part.
    """
    boundary = "deepseek-suite-" + uuid.uuid4().hex
    chunks: list[bytes] = []
    for part in parts:
        headers = [f"--{boundary}", f'Content-Disposition: form-data; name="{part["name"]}"']
        if "filename" in part:
            headers[1] += f'; filename="{part["filename"]}"'
            headers.append(f"Content-Type: {part.get('type') or 'application/octet-stream'}")
            payload = part["content"]
        else:
            value = part["value"]
            payload = value.encode("utf-8") if isinstance(value, str) else value
        head = "\r\n".join(headers) + "\r\n\r\n"
        chunks.append(head.encode("utf-8") + payload + b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def file_part(path: Path) -> dict[str, Any]:
    """Describe a local file as a multipart part named `file`."""
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return {"name": "file", "filename": path.name, "type": mime, "content": path.read_bytes()}
