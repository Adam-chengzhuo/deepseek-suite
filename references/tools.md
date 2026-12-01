# search and fetch

Two paid, stateless web tools. Both return the full text the API sent; nothing
is clipped locally.

## search

```
python3 scripts/ds.py search "rust async runtime comparison" --json
python3 scripts/ds.py search "site:arxiv.org after:2026-01-01 diffusion" --need-content --count 5 --json
```

Endpoint: `POST /v1/tools/search`, timeout 120 s, retries 429/5xx twice.

| Flag | Default | Meaning |
| --- | --- | --- |
| `query` (positional) | required | the search string, operators allowed |
| `--count` | 10 | results to return, 1-50 |
| `--need-content` | off | also return the page text of each result |
| `--ori-question` | none | the user's original question; improves ranking |
| `--localization` | none | locale hint such as `en-us` or `zh-cn` |
| `--json` | text | print one JSON object |

Query operators: `site:example.com`, `-site:example.com`, `OR`, `"exact phrase"`,
`lang:en`, `after:2026-01-01`, `before:2026-06-01`. Operators combine.

Response:

```json
{
  "query": "rust async runtime comparison",
  "count": 10,
  "results": [
    {
      "title": "...",
      "url": "https://...",
      "site_name": "...",
      "date": "2026-02-11",
      "snippet": "...",
      "summary": "...",
      "content": "full page text, present with --need-content",
      "authority": 0.83,
      "rerank_score": 0.91
    }
  ]
}
```

Notes:

- `content` is the whole page text, so a `--need-content` result can be large.
  Default to a plain snippet search and `fetch` only the pages you need; when
  you do use `--need-content`, redirect the JSON to a file and `grep` it
  instead of loading it into the conversation or re-searching.
- `authority` and `rerank_score` are ranking hints from the server; higher is
  better. There is no local filtering or re-sorting.
- `count` echoes how many results actually came back, not the requested number.
- Search spends money per successful call: see the price table below.

## fetch

```
python3 scripts/ds.py fetch https://example.com/article --json
python3 scripts/ds.py fetch https://example.com/report.pdf   # PDFs work too
```

Endpoint: `POST /v1/tools/fetch`, timeout 120 s, retries 429/5xx twice.

| Flag | Default | Meaning |
| --- | --- | --- |
| `url` (positional) | required | absolute `http`/`https` URL |
| `--json` | text | print one JSON object |

Response:

```json
{ "url": "https://example.com/article", "title": "Article title", "text": "# Markdown of the page" }
```

Notes:

- The body arrives as Markdown: headings, lists and links are preserved, which
  makes it a better input for a reader than raw HTML.
- The text is returned in full. A very long page means a very long JSON object,
  so pipe it to a file (`> page.json`) and read slices when you only need a part.
- Pages that need a login, a cookie wall, or heavy JavaScript may come back
  empty or partial; that is the server's crawl, not an error - fall back to
  `search --need-content` or to the user's own browser.
- `fetch` on a PDF returns extracted text; for layout-sensitive documents use
  `ocr --purpose rich_layout_recognition` instead (see [media](media.md)).

## Prices

| Call | Price |
| --- | --- |
| `search`, successful request | CNY 5 per 1000 requests |
| `fetch`, successful request | CNY 5 per 1000 requests |

Rates are limited-time and set by DeepSeek; `balance` shows what is left. A wide
search loop is the fastest way to burn a budget, so prefer one `search` with
good operators over ten `fetch` calls.
