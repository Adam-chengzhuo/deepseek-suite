# deepseek-suite

An Agent Skill that gives a shell-capable agent DeepSeek's hosted APIs: chat
with live web search, web search, fetch, OCR, ASR, TTS, file uploads and
balance. One Python script, standard library only, no install step.

## Requirements

Python 3.9 or newer, `DEEPSEEK_API_KEY` in the environment, and network access
to `https://api.deepseek.com`. Nothing else - no packages to install.

## Quick start

```bash
export DEEPSEEK_API_KEY=...            # PowerShell: $env:DEEPSEEK_API_KEY = "..."
python3 scripts/ds.py balance          # free, confirms key, network and credit
python3 scripts/ds.py chat "what changed in the EU AI Act this week?" --json
```

## Commands

| Command | What it does |
| --- | --- |
| `chat` | model answer with optional thinking, web search, URL reading, images, uploaded files |
| `search` | ranked web results, optionally with full page text |
| `fetch` | one URL as clean Markdown |
| `upload` | send a document, get a `file_id` for `chat --file-id` |
| `ocr` | text out of a PDF, Office file or image, page by page |
| `asr` | transcript of an audio file |
| `tts` | speech from text, written to a file |
| `balance` | credit and availability (free) |

Each one documents itself:

```bash
python3 scripts/ds.py chat --help
python3 scripts/ds.py ocr --help
```

## Output contract

- `--json` prints exactly one JSON object on stdout, nothing else.
- Without `--json`, stdout holds a short text rendering.
- On failure stdout stays empty and stderr gets one line.
- Exit codes: `0` ok, `2` API or network error, `3` missing key, `64` bad usage.
- Results are never truncated or size-checked locally; `chat`, `fetch`, `ocr`
  and `asr` return the whole text, so redirect long output to a file.

## Environment variables

| Variable | Purpose |
| --- | --- |
| `DEEPSEEK_API_KEY` | required; sent as a bearer token, never printed |
| `DEEPSEEK_BASE_URL` | API root, default `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | default `chat` model, default `deepseek-flash` |
| `DEEPSEEK_OUT_DIR` | where `tts` writes audio, default `./out` beside the skill |

## Documentation

`SKILL.md` is what an agent loads first; `references/` holds detail opened only
when a task needs it: `chat.md`, `tools.md`, `media.md`, `troubleshooting.md`.

## Layout

```
SKILL.md                 agent-facing entry point and routing table
references/              per-area detail, loaded on demand
scripts/ds.py            CLI: parser, dispatch, exit codes
scripts/ds_api.py        one function per subcommand
scripts/ds_http.py       transport, retries, error mapping
scripts/ds_multipart.py  multipart/form-data encoder
scripts/ds_render.py     human-readable rendering
scripts/ds_errors.py     error types and exit codes
tests/test_ds.py         offline tests, no network
```

## Development

```bash
python3 -m pytest -q      # 23 offline tests, no key needed
ruff check .              # lint
ruff format --check .     # formatting
```

## Prices

Search and fetch CNY 5 per 1000 successful requests, OCR CNY 1.5 per 1000 pages,
ASR CNY 0.39 per audio hour, TTS CNY 1.5 per 10000 characters (tool and media
rates are limited-time), `chat` per token, `balance` free. Rates can change.

## License

MIT, see [LICENSE](LICENSE).
