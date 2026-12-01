# chat

Ask the model one question and get text, citations and (optionally) reasoning.
This is the only command that can combine live web search, URL reading, image
vision and uploaded documents in a single request.

```
python3 scripts/ds.py chat "what changed in the EU AI Act this week?" --json
python3 scripts/ds.py chat "compare these two screenshots" --image before.png --image after.png
python3 scripts/ds.py chat "summarize section 4" --file-id file-abc123
```

Endpoint: `POST /chat/completions`. Timeout 900 s. Retries 429 twice with
backoff; a 5xx is *not* retried, because a second attempt would bill the same
tokens twice.

## Flags

| Flag | Default | Meaning |
| --- | --- | --- |
| `prompt` (positional) | required | the question or instruction |
| `--system` | none | system prompt; goes first in `messages` |
| `--model` | `deepseek-flash` | model id, also settable with `DEEPSEEK_MODEL` |
| `--no-thinking` | off | disable thinking mode; faster and cheaper |
| `--effort` | `high` | `high`, `medium` or `low`; only sent while thinking |
| `--no-web-search` | off | withhold the `deepseek_web_search` server tool |
| `--no-read-url` | off | withhold the `deepseek_read_url` server tool |
| `--safety` | `high` | `high`, `medium`, `low`, or `none` to omit the check |
| `--max-tokens` | model default | cap on generated tokens |
| `--reasoning` | off | also return `reasoning` (the model's private trace) |
| `--image PATH` | none | local image, inlined as a data URL, repeatable |
| `--image-url URL` | none | remote image URL, repeatable |
| `--file-id ID` | none | id from `upload`, repeatable |
| `--json` | text | print one JSON object |

## Thinking and tools

- Thinking on, web search on: the model searches and opens pages by itself
  across several reasoning steps. Slowest, best answer, highest token cost.
- Thinking off, web search on: one ordinary search round with citations.
- Thinking on, web search off: use for reasoning, code, or a long-context
  second opinion on text you already have.
- `--no-thinking` removes `reasoning_effort` from the request; the two are
  independent switches on purpose.

## Reading the result

| Field | Meaning |
| --- | --- |
| `answer` | the final text, complete and unmodified |
| `finish_reason` | `stop`, `length`, `content_filter`, `tool_calls` |
| `refused` | `true` when `finish_reason` was `content_filter`; report it, do not retry the same prompt |
| `title` | optional short title the model produced |
| `citations` | `[{title, url}]` from the answer's annotations |
| `tool_calls` | `[{kind, action, status, page, error, sources}]`, each with its `sources` |
| `usage` | token counts as returned by the API |
| `reasoning` | only with `--reasoning` |
| `model` | model id that answered |

If `answer` feels long for your context, that is a reading problem, not a
script problem: `--json` plus `jq`/`grep`, or write the object to a file and
read slices of it. The script never truncates on its own.

If `refused` is true, the safety check or content filter stopped the request.
Explain that to the user and change the approach instead of re-sending.

If `finish_reason` is `length`, raise `--max-tokens` and ask again (that is a
second billed call, so decide first).

## Vision

Local images are read, base64-encoded and inlined as
`data:<mime>;base64,...` blocks with no local validation; the API reports
unsupported types and oversized images itself. Remote images go through
`--image-url` unchanged, so they must be publicly reachable. Vision is the
cheapest way to read a screenshot, chart or photographed page that OCR would
mangle.

## Document Q&A

1. `python3 scripts/ds.py upload report.pdf --json` returns `id` (the `file_id`).
2. `python3 scripts/ds.py chat "what are the risks in section 3?" --file-id <id> --json`.

Uploaded files are referenced as `{"type": "file", "file_id": ...}` blocks, so
they are parsed server-side; no local text extraction is needed. Reuse the same
`file_id` for follow-up questions instead of uploading again. See
[media](media.md) for purposes and expiry.

## Cost

Billed per token at the model's published price, and thinking tokens count.
Practical guidance: `--no-thinking` for lookups and rewrites, thinking for
multi-step research, and never re-run an identical prompt just to compare
outputs - that is two full bills.
