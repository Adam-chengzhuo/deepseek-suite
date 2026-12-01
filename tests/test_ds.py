"""Offline tests for the ds.py CLI and its modules.

Every test replaces `ds_http.http_request`, so nothing here touches the
network and no API credit is spent.
"""

from __future__ import annotations

import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import ds  # noqa: E402
import ds_api  # noqa: E402
import ds_http  # noqa: E402
import ds_multipart  # noqa: E402
import ds_render  # noqa: E402

TOOL_COMMANDS = ("search", "fetch", "ocr", "asr", "tts", "balance")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """A fixed key and no ambient overrides, for every test."""
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    for name in ("DEEPSEEK_BASE_URL", "DEEPSEEK_OUT_DIR"):
        monkeypatch.delenv(name, raising=False)


class Recorder:
    """Stand-in for `http_request`: records calls, replays queued answers."""

    def __init__(self, *responses):
        self.calls: list[dict] = []
        self.responses = list(responses)

    def __call__(self, method, url, headers, data, timeout):
        self.calls.append(
            {"method": method, "url": url, "headers": headers, "data": data, "timeout": timeout}
        )
        answer = self.responses.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def ok_body(payload):
    """One successful HTTP answer carrying a JSON object."""
    return {}, json.dumps(payload).encode("utf-8")


def run(monkeypatch, capsys, argv, *responses):
    """Run the CLI with a fake transport; returns (code, stdout, stderr, recorder)."""
    recorder = Recorder(*responses)
    monkeypatch.setattr(ds_http, "http_request", recorder)
    code = ds.main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err, recorder


# ---------------------------------------------------------------- interface


def listed_commands(help_text: str) -> list[str]:
    """Subcommand names, in order, from the positional table of `ds.py --help`."""
    lines = help_text.split("positional arguments:", 1)[1].splitlines()
    return [line.split()[0] for line in lines[1:] if line.startswith("    ") and line.strip()]


def test_only_the_six_tool_commands(capsys):
    with pytest.raises(SystemExit) as info:
        ds.main(["--help"])
    assert info.value.code == 0
    assert listed_commands(capsys.readouterr().out) == list(TOOL_COMMANDS)


def test_every_command_documents_itself(capsys):
    for name in TOOL_COMMANDS:
        with pytest.raises(SystemExit) as info:
            ds.main([name, "--help"])
        assert info.value.code == 0, name
        assert f"usage: ds.py {name}" in capsys.readouterr().out


# ---------------------------------------------------------------- transport


def test_search_request_shape(monkeypatch, capsys):
    argv = ["search", "hello", "--json", "--base-url", "https://example.test/"]
    code, out, err, recorder = run(monkeypatch, capsys, argv, ok_body({"results": []}))

    assert (code, err) == (0, "")
    assert json.loads(out)["query"] == "hello"
    call = recorder.calls[0]
    assert (call["method"], call["url"]) == ("POST", "https://example.test/v1/tools/search")
    assert call["timeout"] == 120
    assert call["headers"]["Authorization"] == "Bearer test-key"
    assert call["headers"]["Content-Type"] == "application/json"
    assert json.loads(call["data"]) == {"query": "hello", "count": 10, "need_content": False}


def test_balance_get_sends_no_body(monkeypatch, capsys):
    _, _, _, recorder = run(
        monkeypatch, capsys, ["balance", "--json"], ok_body({"is_available": True})
    )

    call = recorder.calls[0]
    assert (call["method"], call["url"], call["data"], call["timeout"]) == (
        "GET",
        "https://api.deepseek.com/user/balance",
        None,
        60,
    )
    assert "Content-Type" not in call["headers"]


def test_http_error_keeps_the_api_wording(monkeypatch):
    error_body = json.dumps(
        {"error": {"type": "insufficient_balance", "message": "top up"}}
    ).encode()

    def fake_urlopen(request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url, 402, "Payment Required", {}, io.BytesIO(error_body)
        )

    monkeypatch.setattr(ds_http.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(ds_http.ApiError) as info:
        ds_http.http_request("GET", "https://api.deepseek.com/user/balance", {}, None, 5)
    assert str(info.value) == "HTTP 402 insufficient_balance: top up"
    assert info.value.status == 402
    assert info.value.exit_code == 2


def test_plain_text_error_body(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url, 500, "Server Error", {}, io.BytesIO(b"gateway is down")
        )

    monkeypatch.setattr(ds_http.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(ds_http.ApiError) as info:
        ds_http.http_request("POST", "https://api.deepseek.com/v1/tools/fetch", {}, b"{}", 5)
    assert str(info.value) == "HTTP 500: gateway is down"


def test_network_failure_is_an_api_error(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise urllib.error.URLError("name resolution failed")

    monkeypatch.setattr(ds_http.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(ds_http.ApiError, match="^network error calling https://api.deepseek.com"):
        ds_http.http_request("GET", "https://api.deepseek.com/user/balance", {}, None, 5)


def test_error_document_inside_a_200_body(monkeypatch, capsys):
    code, out, err, _ = run(
        monkeypatch, capsys, ["balance", "--json"], ok_body({"error": {"message": "bad request"}})
    )
    assert (code, out, err) == (2, "", "error: bad request\n")


def test_the_api_key_is_never_printed(monkeypatch, capsys):
    code, out, err, _ = run(
        monkeypatch, capsys, ["balance", "--json"], ok_body({"is_available": True})
    )
    assert code == 0
    assert "test-key" not in out + err


# ---------------------------------------------------------------- multipart


def test_multipart_body_shape():
    body, content_type = ds_multipart.encode_multipart(
        [
            {"name": "purpose", "value": "text_recognition"},
            {"name": "file", "filename": "notes.txt", "type": "text/plain", "content": b"hello"},
        ]
    )
    boundary = content_type.split("boundary=", 1)[1]
    text = body.decode("utf-8")
    assert content_type.startswith("multipart/form-data; boundary=")
    assert text.startswith(
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="purpose"\r\n\r\ntext_recognition\r\n'
    )
    assert (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="notes.txt"' in text
    )
    assert "Content-Type: text/plain\r\n\r\nhello\r\n" in text
    assert text.endswith(f"--{boundary}--\r\n")
    assert body.count(f"--{boundary}".encode()) == 3  # two parts and the terminator


def test_ocr_sends_the_file_and_the_purpose(monkeypatch, capsys, tmp_path):
    source = tmp_path / "report.pdf"
    source.write_bytes(b"%PDF-1.4 fake")
    argv = ["ocr", str(source), "--json"]
    _, out, _, recorder = run(monkeypatch, capsys, argv, ok_body({"pages": []}))

    call = recorder.calls[0]
    assert call["url"] == "https://api.deepseek.com/v1/tools/ocr"
    assert call["timeout"] == 300
    assert call["headers"]["Content-Type"].startswith("multipart/form-data; boundary=")
    assert b'name="purpose"\r\n\r\ntext_recognition\r\n' in call["data"]
    assert b'filename="report.pdf"' in call["data"]
    assert b"Content-Type: application/pdf" in call["data"]
    assert b"%PDF-1.4 fake" in call["data"]
    assert json.loads(out)["file"] == "report.pdf"


# ---------------------------------------------------------------- retries


def test_tts_is_not_retried(monkeypatch, capsys):
    slept: list[float] = []
    monkeypatch.setattr(ds_http.time, "sleep", slept.append)
    argv = ["tts", "hello", "--json"]
    code, _, err, recorder = run(monkeypatch, capsys, argv, ds_http.ApiError("HTTP 503 busy", 503))

    assert (code, err) == (2, "error: HTTP 503 busy\n")
    assert (len(recorder.calls), slept) == (1, [])


def test_idempotent_calls_retry_twice(monkeypatch, capsys):
    slept: list[float] = []
    monkeypatch.setattr(ds_http.time, "sleep", slept.append)
    argv = ["fetch", "https://example.test/page", "--json"]
    failures = [ds_http.ApiError("HTTP 503 busy", 503)] * 3
    code, _, _, recorder = run(monkeypatch, capsys, argv, *failures)

    assert code == 2
    assert len(recorder.calls) == 3
    assert slept == [1.0, 2.0]


def test_retry_then_success(monkeypatch, capsys):
    monkeypatch.setattr(ds_http.time, "sleep", lambda seconds: None)
    argv = ["balance", "--json"]
    code, out, _, recorder = run(
        monkeypatch,
        capsys,
        argv,
        ds_http.ApiError("HTTP 429 slow down", 429),
        ok_body({"is_available": True}),
    )

    assert code == 0
    assert len(recorder.calls) == 2
    assert json.loads(out)["is_available"] is True


def failing_urlopen(retry_after):
    """A transport that answers every call with HTTP 429 and one header."""

    def fake_urlopen(request, timeout=None):
        headers = {} if retry_after is None else {"Retry-After": retry_after}
        raise urllib.error.HTTPError(
            request.full_url, 429, "Too Many Requests", headers, io.BytesIO(b"{}")
        )

    return fake_urlopen


def test_retry_after_is_read_from_the_429_headers(monkeypatch):
    monkeypatch.setattr(ds_http.urllib.request, "urlopen", failing_urlopen("3"))
    with pytest.raises(ds_http.ApiError) as info:
        ds_http.http_request("GET", "https://api.deepseek.com/user/balance", {}, None, 5)
    assert (info.value.status, info.value.retry_after) == (429, 3.0)


def test_http_date_retry_after_falls_back_to_backoff(monkeypatch):
    monkeypatch.setattr(
        ds_http.urllib.request, "urlopen", failing_urlopen("Wed, 21 Oct 2026 07:28:00 GMT")
    )
    with pytest.raises(ds_http.ApiError) as info:
        ds_http.http_request("GET", "https://api.deepseek.com/user/balance", {}, None, 5)
    assert info.value.retry_after is None


def test_retry_after_is_honoured_on_429(monkeypatch, capsys):
    slept: list[float] = []
    monkeypatch.setattr(ds_http.time, "sleep", slept.append)
    monkeypatch.setattr(ds_http.urllib.request, "urlopen", failing_urlopen("3"))
    code = ds.main(["balance", "--json"])
    captured = capsys.readouterr()

    assert (code, captured.out) == (2, "")
    assert captured.err == "error: HTTP 429: {}\n"  # the error line is unchanged
    assert slept == [3.0, 3.0]


def test_retry_after_is_capped_at_a_minute(monkeypatch, capsys):
    slept: list[float] = []
    monkeypatch.setattr(ds_http.time, "sleep", slept.append)
    monkeypatch.setattr(ds_http.urllib.request, "urlopen", failing_urlopen("600"))
    assert ds.main(["balance", "--json"]) == 2
    capsys.readouterr()

    assert slept == [ds_http.RETRY_MAX_WAIT, ds_http.RETRY_MAX_WAIT]
    assert all(wait <= 60 for wait in slept)


def test_no_retry_after_keeps_the_exponential_backoff(monkeypatch, capsys):
    slept: list[float] = []
    monkeypatch.setattr(ds_http.time, "sleep", slept.append)
    monkeypatch.setattr(ds_http.urllib.request, "urlopen", failing_urlopen(None))
    assert ds.main(["balance", "--json"]) == 2
    capsys.readouterr()

    assert slept == [1.0, 2.0]


# ---------------------------------------------------------------- exit codes


def test_missing_key_exits_3(monkeypatch, capsys):
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    code, out, err, recorder = run(monkeypatch, capsys, ["balance", "--json"])

    assert (code, out, recorder.calls) == (3, "", [])
    assert err.count("\n") == 1
    assert "DEEPSEEK_API_KEY" in err


def test_bad_usage_exits_64(capsys):
    for argv in (["nope"], ["fetch"], ["balance", "--count", "3"]):
        with pytest.raises(SystemExit) as info:
            ds.main(argv)
        assert info.value.code == 64, argv
    assert "usage:" in capsys.readouterr().err


def test_missing_file_exits_64(monkeypatch, capsys):
    code, out, err, recorder = run(monkeypatch, capsys, ["ocr", "does-not-exist.pdf", "--json"])
    assert (code, out, recorder.calls) == (64, "", [])
    assert err == "error: file not found: does-not-exist.pdf\n"


def test_api_error_exits_2(monkeypatch, capsys):
    argv = ["balance", "--json"]
    code, out, err, _ = run(
        monkeypatch, capsys, argv, ds_http.ApiError("HTTP 402 insufficient balance: top up", 402)
    )
    assert (code, out, err) == (2, "", "error: HTTP 402 insufficient balance: top up\n")


# ---------------------------------------------------------------- results


def test_fetch_returns_the_whole_text(monkeypatch, capsys):
    content = "x" * 50000
    argv = ["fetch", "https://example.test/page", "--json"]
    _, out, _, _ = run(monkeypatch, capsys, argv, ok_body({"title": "Page", "content": content}))

    assert json.loads(out)["text"] == content


def test_tts_writes_the_audio_bytes(monkeypatch, capsys, tmp_path):
    target = tmp_path / "voice.wav"
    argv = ["tts", "hello there", "--json", "--output", str(target)]
    code, out, err, recorder = run(
        monkeypatch, capsys, argv, ({"content-type": "audio/wav"}, b"RIFFfake")
    )

    assert (code, err) == (0, "")
    assert target.read_bytes() == b"RIFFfake"
    assert json.loads(out) == {
        "path": str(target),
        "bytes": 8,
        "format": "wav",
        "voice_id": "stella",
    }
    assert json.loads(recorder.calls[0]["data"]) == {
        "text": "hello there",
        "voice_id": "stella",
        "format": "wav",
        "filter_markdown": True,
    }


def test_tts_write_failure_is_one_line_and_exit_2(monkeypatch, capsys, tmp_path):
    def refuse(self, data):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(ds_api.Path, "write_bytes", refuse)
    target = tmp_path / "voice.wav"
    argv = ["tts", "hello there", "--output", str(target)]
    code, out, err, _ = run(monkeypatch, capsys, argv, ({"content-type": "audio/wav"}, b"RIFF"))

    assert (code, out) == (2, "")
    assert err.count("\n") == 1
    assert err.startswith(f"error: cannot write audio to {target}: ")
    assert not target.exists()


def test_balance_normalization(monkeypatch, capsys):
    body = {
        "is_available": True,
        "balance_infos": [
            {
                "currency": "CNY",
                "total_balance": "12.50",
                "granted_balance": "2.50",
                "topped_up_balance": "10.00",
            }
        ],
    }
    recorder = Recorder(ok_body(body), ok_body(body))
    monkeypatch.setattr(ds_http, "http_request", recorder)

    assert ds.main(["balance", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "is_available": True,
        "balances": [
            {"currency": "CNY", "total": "12.50", "granted": "2.50", "topped_up": "10.00"}
        ],
    }
    assert ds.main(["balance"]) == 0
    assert (
        capsys.readouterr().out
        == "available: yes\nCNY: total 12.50 (granted 2.50, topped up 10.00)\n"
    )


def test_ocr_normalizes_pages_and_joined_text(monkeypatch, capsys, tmp_path):
    body = {
        "purpose": "rich_layout_recognition",
        "pages": [{"index": 0, "text": "one"}, {"index": 1, "text": "two"}],
    }
    source = tmp_path / "scan.png"
    source.write_bytes(b"fake-png")
    argv = ["ocr", str(source), "--purpose", "rich_layout_recognition", "--json"]
    code, out, _, recorder = run(monkeypatch, capsys, argv, ok_body(body))

    assert code == 0
    result = json.loads(out)
    assert result["page_count"] == 2
    assert result["text"] == "one\n\ntwo"
    assert result["purpose"] == "rich_layout_recognition"
    assert b'name="purpose"\r\n\r\nrich_layout_recognition\r\n' in recorder.calls[0]["data"]


def test_search_keeps_full_content_and_sends_only_given_options(monkeypatch, capsys):
    body = {
        "results": [
            {"title": "T", "url": "https://example.test", "content": "z" * 5000, "unknown": 1}
        ]
    }
    argv = ["search", "query", "--json", "--need-content", "--count", "3"]
    _, out, _, recorder = run(monkeypatch, capsys, argv, ok_body(body))

    row = json.loads(out)["results"][0]
    assert row["content"] == "z" * 5000
    assert "unknown" not in row
    assert json.loads(recorder.calls[0]["data"]) == {
        "query": "query",
        "count": 3,
        "need_content": True,
    }


def test_search_text_rendering_keeps_date_and_authority(monkeypatch, capsys):
    body = {
        "results": [
            {
                "title": "突破1600万辆！新能源汽车刷新纪录",
                "url": "https://example.test/a",
                "site_name": "上海证券报",
                "date": "2026-01-14T08:30:00+08:00",
                "authority": 4,
                "snippet": "never printed in human mode",
            },
            {"title": "No signals", "url": "https://example.test/b", "date": None},
        ]
    }
    argv = ["search", "question", "--count", "2"]
    code, out, err, _ = run(monkeypatch, capsys, argv, ok_body(body))

    assert (code, err) == (0, "")
    assert out == (
        "2 results for: question\n"
        "1. [2026-01-14] 突破1600万辆！新能源汽车刷新纪录 - 上海证券报 (authority 4)\n"
        "   https://example.test/a\n"
        "2. [no date] No signals\n"
        "   https://example.test/b\n"
    )
    assert "never printed" not in out


def test_search_text_rendering_keeps_a_fractional_authority():
    assert (
        ds_render.render(
            "search",
            {
                "query": "q",
                "count": 1,
                "results": [{"title": "T", "url": "u", "authority": 0.83}],
            },
        )
        == "1 results for: q\n1. [no date] T (authority 0.83)\n   u"
    )
