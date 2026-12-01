"""Offline tests for the retrieval-fidelity bench scoring.

Every case here is built from fake in-memory hits; `FakeClient` stands in for
the live searches and fetches, so no test touches the network or spends credit.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import run as bench_run  # noqa: E402
import runner  # noqa: E402
from ds_errors import ApiError  # noqa: E402

CASE = {
    "id": "demo",
    "tag": "medical",
    "question": "q",
    "gold": r"140/90|130/80",
    "domains": ["nhc.gov.cn"],
    "note": "n",
}


def hit(url, text="", date=None):
    """One search hit with the fields the bench reads."""
    return {"url": url, "title": "t", "snippet": text, "date": date}


class FakeClient:
    """Replays queued search hits and fetch answers; records what was asked."""

    def __init__(self, hits, pages=None):
        self.hits = hits
        self.pages = pages or {}
        self.searched: list[str] = []
        self.fetched: list[str] = []

    def search(self, question):
        self.searched.append(question)
        return self.hits

    def fetch(self, url):
        self.fetched.append(url)
        answer = self.pages[url]
        if isinstance(answer, Exception):
            raise answer
        return answer


# ---------------------------------------------------------------- host matching


def test_authoritative_host_matches_on_suffix_not_substring():
    assert runner.is_authoritative("https://www.nhc.gov.cn/a/b.htm", ["nhc.gov.cn"])
    assert runner.is_authoritative("https://nhc.gov.cn/a", ["nhc.gov.cn"])
    assert not runner.is_authoritative("https://fakenhc.gov.cn/a", ["nhc.gov.cn"])
    assert not runner.is_authoritative("https://nhc.gov.cn.evil.test/a", ["nhc.gov.cn"])


def test_www_is_stripped_before_matching():
    assert runner.host_of("https://WWW.Who.int/x") == "who.int"
    assert runner.is_authoritative("https://www.who.int/x", ["who.int"])


# ---------------------------------------------------------------- search metrics


def test_snippet_recall_reads_the_whole_hit_json():
    hits = [
        hit("https://example.test/a", "unrelated"),
        hit("https://x.test/b", "cutoff 130/80 mmHg"),
    ]
    scored = runner.score_case(CASE, hits, top=5)

    assert scored["snippet_recall"] is True
    assert scored["auth_top5"] is False


def test_authority_only_counts_the_top_window():
    hits = [hit("https://example.test/a"), hit("https://www.nhc.gov.cn/guide", "140/90")]
    assert runner.score_case(CASE, hits, top=2)["auth_top5"] is True
    assert runner.score_case(CASE, hits, top=1)["auth_top5"] is False
    assert runner.score_case(CASE, hits, top=2)["auth_urls"] == ["https://www.nhc.gov.cn/guide"]


def test_gold_is_case_insensitive_and_alternating():
    case = dict(CASE, gold=r"gold pattern|another")
    assert runner.gold_match(case["gold"], "A GOLD PATTERN here")
    assert runner.gold_match(case["gold"], "an ANOTHER one")


def test_bad_gold_pattern_is_bad_usage():
    with pytest.raises(runner.UsageError):
        runner.gold_match("unclosed(", "text")


def test_freshness_ignores_a_missing_date():
    case = dict(CASE, year=2024)
    assert runner.freshness(case, hit("https://nhc.gov.cn/a", date="2024-03-01")) is True
    assert runner.freshness(case, hit("https://nhc.gov.cn/a", date="2022-03-01")) is False
    assert runner.freshness(case, hit("https://nhc.gov.cn/a", date=None)) is None
    assert runner.freshness(CASE, hit("https://nhc.gov.cn/a", date="2024-03-01")) is None


# ---------------------------------------------------------------- page metrics


def test_fetch_targets_prefer_an_allow_listed_hit():
    hits = [hit("https://example.test/a"), hit("https://www.nhc.gov.cn/b")]
    assert runner.fetch_targets(CASE, hits, top=5, limit=1) == ["https://www.nhc.gov.cn/b"]
    assert runner.fetch_targets(CASE, hits, top=5, limit=2) == [
        "https://www.nhc.gov.cn/b",
        "https://example.test/a",
    ]


def test_page_recall_hit(tmp_path):
    hits = [hit("https://www.nhc.gov.cn/guide", "140/90")]
    client = FakeClient(hits, {"https://www.nhc.gov.cn/guide": "# Guide\n\nat 140/90 mmHg"})
    result = runner.run_case(CASE, client, out_dir=tmp_path)

    assert result["page_recall"] is True
    assert client.fetched == ["https://www.nhc.gov.cn/guide"]
    cached = Path(result["pages"][0]["path"])
    assert "140/90" in cached.read_text(encoding="utf-8")
    assert json.loads((tmp_path / "demo" / "search.json").read_text(encoding="utf-8"))


def test_fetch_error_is_excluded_from_the_page_denominator(tmp_path):
    hits = [hit("https://www.nhc.gov.cn/guide", "140/90")]
    client = FakeClient(hits, {"https://www.nhc.gov.cn/guide": ApiError("HTTP 404 gone")})
    result = runner.run_case(CASE, client, out_dir=tmp_path)
    summary = runner.summarize([result])

    assert result["page_recall"] is None
    assert result["fetch_errors"][0]["error"] == "HTTP 404 gone"
    assert summary["page_recall"] == [0, 0]
    assert summary["fetch_error_rate"] == [1, 1]
    assert summary["excluded_from_page_recall"] == 1
    assert runner.format_rate(summary["page_recall"]) == "0/0 (n/a)"


def test_summary_counts_each_rate_over_its_own_denominator():
    good = runner.run_case(
        CASE,
        FakeClient(
            [hit("https://www.nhc.gov.cn/a", "140/90")], {"https://www.nhc.gov.cn/a": "140/90"}
        ),
        out_dir="/tmp/bench-offline",
    )
    stale = runner.run_case(
        dict(CASE, id="stale", year=2024),
        FakeClient(
            [hit("https://www.nhc.gov.cn/b", "130/80", date="2021-01-01")],
            {"https://www.nhc.gov.cn/b": "nothing here"},
        ),
        out_dir="/tmp/bench-offline",
    )
    summary = runner.summarize([good, stale])

    assert summary["auth_top5"] == [2, 2]
    assert summary["snippet_recall"] == [2, 2]
    assert summary["page_recall"] == [1, 2]
    assert summary["fetch_error_rate"] == [0, 2]
    assert summary["fresh"] == [0, 1]
    assert summary["unscored_freshness"] == 1


# ---------------------------------------------------------------- report


def test_dry_run_lists_cases_and_spends_nothing(capsys, monkeypatch):
    def explode(*args, **kwargs):
        raise AssertionError("a dry run must not call the API")

    monkeypatch.setattr(runner.LiveClient, "search", explode)
    code = bench_run.main(["--tag", "physics"])

    assert code == 0
    out = capsys.readouterr().out
    assert "4 cases selected" in out
    assert "estimated spend: 0.040 CNY" in out
    assert "dry run" in out


def test_report_renders_the_four_rates():
    result = runner.run_case(
        CASE,
        FakeClient(
            [hit("https://www.nhc.gov.cn/a", "140/90")], {"https://www.nhc.gov.cn/a": "140/90"}
        ),
        out_dir="/tmp/bench-offline",
    )
    report = {
        "top": 5,
        "fetch_per_case": 1,
        "out_dir": "/tmp/bench-offline",
        "results": [result],
        "summary": runner.summarize([result]),
        "calls": {"search": 1, "fetch": 1},
        "spend_cny": 0.01,
        "elapsed_seconds": 0.0,
    }
    text = runner.render_text(report)
    markdown = runner.render_markdown(report)

    assert "auth_top5           1/1 (100%)" in text
    assert "snippet_recall      1/1 (100%)" in text
    assert "page_recall         1/1 (100%)" in text
    assert "fetch_error_rate    0/1 (0%)" in text
    assert "| page_recall | 1/1 (100%)" in markdown
    assert runner.CAVEAT in text and runner.CAVEAT in markdown
