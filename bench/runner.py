"""Load the case bank, run searches and fetches, score, and render the report.

Manual-run and standard library only. The bench reuses `scripts/ds_api.py` and
`scripts/ds_http.py` in process: no CLI shelling out, no duplicated HTTP code.
`LiveClient` is the only seam that spends money; every scoring function is
pure, so the tests drive them with fake in-memory hits.

What it measures, per case:

* `auth_top5` - an allow-listed host appears in the top-N `search` hits.
* `snippet_recall` - the gold value is present in the top-N hit JSON.
* `page_recall` - the gold value is present in the text of a fetched page.
  Cases whose fetches all failed are excluded from its denominator, because a
  404 on a paywalled journal is a target problem, not a retrieval miss.
* `fetch_error_rate` - how often `fetch` fails outright.

It measures retrieval fidelity only: whether the right authoritative page was
found and the value was carried through unaltered. It never judges whether a
medical or scientific claim is true.

The case bank `cases.json` is a JSON list (JSON has no comments, so the schema
lives here). Every case is:

    {
      "id": "hypertension-cn-cutoff",   # unique, used as the cache directory name
      "tag": "medical",                 # medical, physics or data
      "question": "...",                # sent to search verbatim
      "gold": "140/90|130/80",          # regex, alternation allowed
      "domains": ["nhc.gov.cn"],        # allow-listed hosts, matched on suffix
      "year": 2024,                     # optional: enables the freshness metric
      "note": "why this is the gold"    # optional for the loader, required here
    }

`gold` is matched case-insensitively with `re.search` against the JSON dump of
the top-N hits and against the fetched page text. A `domains` entry matches the
URL host or any subdomain of it, ignoring a leading `www.`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

BENCH_DIR = Path(__file__).resolve().parent
SKILL_DIR = BENCH_DIR.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ds_api import DEFAULT_SEARCH_COUNT, cmd_fetch, cmd_search  # noqa: E402
from ds_errors import UsageError  # noqa: E402

CASES_PATH = BENCH_DIR / "cases.json"
DEFAULT_TOP = 5
DEFAULT_FETCH_PER_CASE = 1
DEFAULT_OUT_DIR = "out/bench"

# Per successful request. Kept in one block so a price change is a one-line edit.
SEARCH_CNY = 0.005
FETCH_CNY = 0.005

CASE_FIELDS = ("id", "tag", "question", "gold", "domains", "note")
CASE_TAGS = ("medical", "physics", "data")
YEAR_WIDTH = 4
PAGE_NAME_LIMIT = 80

CAVEAT = (
    "Retrieval fidelity only: the scores say whether an authoritative page was found and "
    "the value survived, not whether the medical or scientific claim is correct."
)


# ------------------------------------------------------------------ case bank


def load_cases(path: Path | str = CASES_PATH) -> list[dict[str, Any]]:
    """Read and validate the case bank, or fail as bad usage."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise UsageError(f"cannot read case bank {path}: {exc.strerror or exc}") from exc
    except ValueError as exc:
        raise UsageError(f"case bank {path} is not valid JSON: {exc}") from exc
    if not isinstance(raw, list) or not raw:
        raise UsageError(f"case bank {path} must be a non-empty JSON list")
    seen: set[str] = set()
    for index, case in enumerate(raw, start=1):
        where = f"case #{index} in {path}"
        if not isinstance(case, dict):
            raise UsageError(f"{where} is not an object")
        missing = [field for field in CASE_FIELDS if not case.get(field)]
        if missing:
            raise UsageError(f"{where} is missing {', '.join(missing)}")
        if case["tag"] not in CASE_TAGS:
            raise UsageError(f"{where} has unknown tag {case['tag']!r}")
        if not isinstance(case["domains"], list) or not all(
            isinstance(domain, str) and domain for domain in case["domains"]
        ):
            raise UsageError(f"{where} needs a non-empty list of domain strings")
        if case["id"] in seen:
            raise UsageError(f"{where} repeats the id {case['id']!r}")
        if not isinstance(case.get("year", 0), int):
            raise UsageError(f"{where} has a non-integer year")
        gold_match(case["gold"], "")  # compiles the pattern; bad regex is bad usage
        seen.add(case["id"])
    return raw


def select_cases(
    cases: Sequence[dict[str, Any]],
    ids: Iterable[str] = (),
    tags: Iterable[str] = (),
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Filter by id and tag; `--limit` keeps the first N of the bank order."""
    ids, tags = list(ids), list(tags)
    known_ids = {case["id"] for case in cases}
    unknown = [name for name in ids if name not in known_ids]
    if unknown:
        raise UsageError(f"unknown case id: {', '.join(unknown)}")
    unknown = [name for name in tags if name not in CASE_TAGS]
    if unknown:
        raise UsageError(f"unknown tag: {', '.join(unknown)}")
    if limit is not None and limit < 1:
        raise UsageError("--limit must be at least 1")
    chosen = [
        case
        for case in cases
        if (not ids or case["id"] in ids) and (not tags or case["tag"] in tags)
    ]
    if not chosen:
        raise UsageError("no cases selected")
    return chosen[:limit] if limit is not None else chosen


# ------------------------------------------------------------------ scoring


def host_of(url: str) -> str:
    """Lower-cased host of a URL without a leading `www.`."""
    host = (urlparse(url or "").hostname or "").lower()
    return host[len("www.") :] if host.startswith("www.") else host


def is_authoritative(url: str, domains: Sequence[str]) -> bool:
    """True when the host is allow-listed or sits under an allow-listed host."""
    host = host_of(url)
    return bool(host) and any(host == domain or host.endswith("." + domain) for domain in domains)


def gold_match(pattern: str, text: str) -> bool:
    """Case-insensitive `re.search` of the case's gold pattern."""
    try:
        return re.search(pattern, text, re.IGNORECASE) is not None
    except re.error as exc:
        raise UsageError(f"bad gold pattern {pattern!r}: {exc}") from exc


def freshness(case: dict[str, Any], hit: dict[str, Any] | None) -> bool | None:
    """Whether the best authoritative hit is dated `year` or later.

    A case without a year, an absent hit or a missing date is neither fresh nor
    stale: the answer is None and the case stays out of that denominator.
    """
    year = case.get("year")
    if not year or hit is None:
        return None
    stamp = str(hit.get("date") or "")[:YEAR_WIDTH]
    return int(stamp) >= int(year) if stamp.isdigit() else None


def score_case(case: dict[str, Any], hits: Sequence[dict[str, Any]], top: int) -> dict[str, Any]:
    """The search-side metrics for one case: authority, snippet, freshness."""
    window = list(hits)[:top]
    authoritative = [
        hit for hit in window if is_authoritative(str(hit.get("url") or ""), case["domains"])
    ]
    return {
        "auth_top5": bool(authoritative),
        "snippet_recall": gold_match(case["gold"], json.dumps(window, ensure_ascii=False)),
        "fresh": freshness(case, authoritative[0] if authoritative else None),
        "auth_urls": [str(hit.get("url") or "") for hit in authoritative],
    }


def fetch_targets(
    case: dict[str, Any], hits: Sequence[dict[str, Any]], top: int, limit: int
) -> list[str]:
    """Allow-listed hits first, then the rest of the window, de-duplicated."""
    window = list(hits)[:top]
    allow = [
        str(hit.get("url") or "")
        for hit in window
        if is_authoritative(str(hit.get("url") or ""), case["domains"])
    ]
    others = [
        str(hit.get("url") or "")
        for hit in window
        if not is_authoritative(str(hit.get("url") or ""), case["domains"])
    ]
    return list(dict.fromkeys(url for url in allow + others if url))[:limit]


# ------------------------------------------------------------------ live calls


class LiveClient:
    """Searches and fetches through the skill's own modules, in process."""

    def __init__(self, count: int = DEFAULT_SEARCH_COUNT) -> None:
        self.count = max(count, 1)

    def search(self, question: str) -> list[dict[str, Any]]:
        args = argparse.Namespace(
            query=question,
            count=self.count,
            need_content=False,
            ori_question=question,
            localization=None,
            base_url=None,
            out_dir=None,
        )
        return list(cmd_search(args).get("results") or [])

    def fetch(self, url: str) -> str:
        args = argparse.Namespace(url=url, base_url=None, out_dir=None)
        return str(cmd_fetch(args).get("text") or "")


# ------------------------------------------------------------------ running


def page_filename(index: int, url: str) -> str:
    """A stable, readable name for one cached page: `01-host-path.md`."""
    parts = urlparse(url)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{parts.hostname or 'page'}{parts.path}")
    return f"{index:02d}-{stem.strip('-')[:PAGE_NAME_LIMIT] or 'page'}.md"


def write_text(path: Path, text: str) -> Path:
    """Write one cache file, turning a disk problem into bad usage."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise UsageError(f"cannot write {path}: {exc.strerror or exc}") from exc
    return path


def run_case(
    case: dict[str, Any],
    client: Any,
    *,
    top: int = DEFAULT_TOP,
    fetch_per_case: int = DEFAULT_FETCH_PER_CASE,
    out_dir: Path | str = DEFAULT_OUT_DIR,
) -> dict[str, Any]:
    """Search, score, fetch up to `fetch_per_case` pages, and cache them."""
    started = time.monotonic()
    hits = list(client.search(case["question"]))
    scored = score_case(case, hits, top)
    targets = fetch_targets(case, hits, top, fetch_per_case)
    cache = Path(out_dir) / case["id"]
    write_text(
        cache / "search.json",
        json.dumps(hits[:top], ensure_ascii=False, indent=2) + "\n",
    )
    pages: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for index, url in enumerate(targets, start=1):
        try:
            text = client.fetch(url)
        except Exception as exc:  # one failed target must not end the run
            errors.append({"url": url, "error": str(exc)})
            continue
        path = write_text(cache / page_filename(index, url), text)
        pages.append({"url": url, "path": str(path), "recall": gold_match(case["gold"], text)})
    page_recall = any(page["recall"] for page in pages) if pages else None
    return {
        "id": case["id"],
        "tag": case["tag"],
        "question": case["question"],
        "gold": case["gold"],
        "year": case.get("year"),
        **scored,
        "hits": len(hits),
        "targets": targets,
        "pages": pages,
        "fetch_errors": errors,
        "page_recall": page_recall,
        "seconds": round(time.monotonic() - started, 1),
    }


def run_bench(
    cases: Sequence[dict[str, Any]],
    client: Any,
    *,
    top: int = DEFAULT_TOP,
    fetch_per_case: int = DEFAULT_FETCH_PER_CASE,
    out_dir: Path | str = DEFAULT_OUT_DIR,
) -> dict[str, Any]:
    """Run every case and return the JSON-ready report."""
    started = time.monotonic()
    results = [
        run_case(case, client, top=top, fetch_per_case=fetch_per_case, out_dir=out_dir)
        for case in cases
    ]
    searches = len(results)
    fetches = sum(len(result["pages"]) for result in results)
    return {
        "top": top,
        "fetch_per_case": fetch_per_case,
        "out_dir": str(out_dir),
        "results": results,
        "summary": summarize(results),
        "calls": {"search": searches, "fetch": fetches},
        "spend_cny": round(searches * SEARCH_CNY + fetches * FETCH_CNY, 3),
        "elapsed_seconds": round(time.monotonic() - started, 1),
    }


def summarize(results: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """The four rates plus freshness, each as [hits, denominator]."""
    total = len(results)
    pageable = [result for result in results if result["page_recall"] is not None]
    dated = [result for result in results if result["fresh"] is not None]
    attempts = sum(len(result["pages"]) + len(result["fetch_errors"]) for result in results)
    errors = sum(len(result["fetch_errors"]) for result in results)
    return {
        "cases": total,
        "auth_top5": [sum(1 for result in results if result["auth_top5"]), total],
        "snippet_recall": [sum(1 for result in results if result["snippet_recall"]), total],
        "page_recall": [sum(1 for result in pageable if result["page_recall"]), len(pageable)],
        "fetch_error_rate": [errors, attempts],
        "fresh": [sum(1 for result in dated if result["fresh"]), len(dated)],
        "excluded_from_page_recall": total - len(pageable),
        "unscored_freshness": total - len(dated),
    }


# ------------------------------------------------------------------ rendering


def format_rate(pair: Sequence[int]) -> str:
    """`n/N (pp%)`, with an explicit n/a when nothing landed in the denominator."""
    hits, total = int(pair[0]), int(pair[1])
    if not total:
        return "0/0 (n/a)"
    return f"{hits}/{total} ({100 * hits / total:.0f}%)"


def estimate(cases: Sequence[dict[str, Any]], fetch_per_case: int) -> dict[str, Any]:
    """The worst-case spend of a live run, before a single call is made."""
    searches = len(cases)
    fetches = searches * fetch_per_case
    return {
        "cases": searches,
        "search_calls": searches,
        "fetch_calls": fetches,
        "spend_cny": round(searches * SEARCH_CNY + fetches * FETCH_CNY, 3),
    }


def render_plan(cases: Sequence[dict[str, Any]], fetch_per_case: int) -> str:
    """The dry-run listing: every selected case, then the estimated spend."""
    lines = [f"{len(cases)} cases selected:"]
    width = max(len(case["id"]) for case in cases)
    for case in cases:
        lines.append(f"  {case['id']:<{width}}  {case['tag']:<7}  {case['question']}")
    plan = estimate(cases, fetch_per_case)
    lines.append("")
    lines.append(
        f"estimated spend: {plan['spend_cny']:.3f} CNY "
        f"({plan['search_calls']} searches x {SEARCH_CNY} + "
        f"{plan['fetch_calls']} fetches x {FETCH_CNY}); "
        "fetches are only charged when they succeed"
    )
    lines.append("dry run: no API call was made; add --live to spend it")
    return "\n".join(lines)


def verdict(result: dict[str, Any]) -> str:
    """`ok` when authority, snippet and page all held, else `miss`."""
    if not (result["auth_top5"] and result["snippet_recall"]):
        return "miss"
    return "miss" if result["page_recall"] is False else "ok"


def render_text(report: dict[str, Any]) -> str:
    """The human scorecard: one line per case, then the summary table."""
    lines: list[str] = []
    width = max(len(result["id"]) for result in report["results"])
    for index, result in enumerate(report["results"], start=1):
        flags = [
            f"auth={int(result['auth_top5'])}",
            f"snippet={int(result['snippet_recall'])}",
            f"page={'-' if result['page_recall'] is None else int(result['page_recall'])}",
        ]
        if result["fresh"] is not None:
            flags.append(f"fresh={int(result['fresh'])}")
        if result["fetch_errors"]:
            flags.append(f"fetch_err={len(result['fetch_errors'])}")
        lines.append(
            f"[{index:02d}] {verdict(result):<4} {result['id']:<{width}}  "
            f"{result['tag']:<7}  " + " ".join(flags)
        )
    summary = report["summary"]
    fetches = report["calls"]["fetch"]
    lines += [
        "",
        "summary",
        f"  cases               {summary['cases']}",
        f"  auth_top5           {format_rate(summary['auth_top5'])}",
        f"  snippet_recall      {format_rate(summary['snippet_recall'])}",
        f"  page_recall         {format_rate(summary['page_recall'])}"
        f"  (excluded: {summary['excluded_from_page_recall']} without a fetched page)",
        f"  fetch_error_rate    {format_rate(summary['fetch_error_rate'])}",
        f"  fresh               {format_rate(summary['fresh'])}"
        f"  (not scored: {summary['unscored_freshness']} without a dated authoritative hit)",
        f"  wall time           {report['elapsed_seconds']}s",
        f"  spend               {report['spend_cny']:.3f} CNY "
        f"({report['calls']['search']} searches, {fetches} successful fetches)",
        f"  page cache          {report['out_dir']}",
        "",
        CAVEAT,
    ]
    return "\n".join(lines)


def render_markdown(report: dict[str, Any]) -> str:
    """A Markdown scorecard with the per-case table and the misses in detail."""
    summary = report["summary"]
    lines = [
        "# Retrieval-fidelity bench scorecard",
        "",
        f"{summary['cases']} cases, top {report['top']}, up to "
        f"{report['fetch_per_case']} fetched page(s) per case.",
        "",
        "| # | case | tag | auth | snippet | page | fresh |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for index, result in enumerate(report["results"], start=1):
        page = "-" if result["page_recall"] is None else ("yes" if result["page_recall"] else "no")
        fresh = "-" if result["fresh"] is None else ("yes" if result["fresh"] else "stale")
        lines.append(
            f"| {index} | {result['id']} | {result['tag']} | "
            f"{'yes' if result['auth_top5'] else 'no'} | "
            f"{'yes' if result['snippet_recall'] else 'no'} | {page} | {fresh} |"
        )
    lines += [
        "",
        "## Summary",
        "",
        "| metric | rate |",
        "| --- | --- |",
        f"| auth_top5 | {format_rate(summary['auth_top5'])} |",
        f"| snippet_recall | {format_rate(summary['snippet_recall'])} |",
        f"| page_recall | {format_rate(summary['page_recall'])} "
        f"({summary['excluded_from_page_recall']} cases had no fetched page) |",
        f"| fetch_error_rate | {format_rate(summary['fetch_error_rate'])} |",
        f"| fresh | {format_rate(summary['fresh'])} "
        f"({summary['unscored_freshness']} cases unscored) |",
        "",
        f"Wall time {report['elapsed_seconds']}s, estimated spend "
        f"{report['spend_cny']:.3f} CNY ({report['calls']['search']} searches, "
        f"{report['calls']['fetch']} successful fetches). Pages are cached under "
        f"`{report['out_dir']}` for inspection.",
        "",
    ]
    misses = [result for result in report["results"] if verdict(result) != "ok"]
    if misses:
        lines += ["## Misses", ""]
        for result in misses:
            lines.append(
                f"- `{result['id']}`: auth {int(result['auth_top5'])}, "
                f"snippet {int(result['snippet_recall'])}, "
                f"page {'-' if result['page_recall'] is None else int(result['page_recall'])}; "
                f"gold `{result['gold']}`"
            )
            for page in result["pages"]:
                lines.append(f"  - fetched {page['url']} -> `{page['path']}`")
            for error in result["fetch_errors"]:
                lines.append(f"  - fetch failed {error['url']}: {error['error']}")
        lines.append("")
    lines += [CAVEAT, ""]
    return "\n".join(lines)


def write_markdown(report: dict[str, Any], path: Path | str) -> Path:
    """Write the Markdown scorecard, failing as bad usage on a disk problem."""
    return write_text(Path(path), render_markdown(report))
