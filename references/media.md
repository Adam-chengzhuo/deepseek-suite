# media: upload, ocr, asr, tts

Files in, text out, or text in, audio out. Everything here is multipart upload
except `tts`, and every result is returned in full.

## upload

```
python3 scripts/ds.py upload report.pdf --json
python3 scripts/ds.py upload notes.md --purpose user_data --expires-hours 24 --json
```

Endpoint: `POST /files`, timeout 900 s, retries 429/5xx twice.

| Flag | Default | Meaning |
| --- | --- | --- |
| `file` (positional) | required | local path |
| `--purpose` | `auto` | `user_data`, `text_recognition`, `rich_layout_recognition` |
| `--expires-hours` | never | `expires_after` window anchored at creation |

`auto` resolves to `text_recognition` for `.pdf`, `.doc`, `.docx`, `.ppt`,
`.pptx` (files the model cannot parse directly) and to `user_data` for
everything else.

Response (abridged): `{"file": "report.pdf", "purpose": "text_recognition", "id": "file-abc123", ...}`
plus whatever else the API returns. The `id` is the `file_id` for
`chat --file-id`; one upload can back many questions.

## ocr

```
python3 scripts/ds.py ocr scan.pdf --json
python3 scripts/ds.py ocr invoice.png --purpose rich_layout_recognition --json
```

Endpoint: `POST /v1/tools/ocr`, timeout 300 s, retries 429/5xx twice.

| Flag | Default | Meaning |
| --- | --- | --- |
| `file` (positional) | required | PDF, Office file or image |
| `--purpose` | `text_recognition` | or `rich_layout_recognition` for bounding boxes |
| `--json` | text | print one JSON object |

Response:

```json
{
  "file": "scan.pdf",
  "purpose": "text_recognition",
  "page_count": 3,
  "pages": [{ "index": 0, "text": "...", "finish_reason": "stop" }],
  "text": "page one\n\npage two\n\npage three"
}
```

- `pages` is the untouched per-page payload from the API, so any extra field the
  service adds stays visible.
- `text` is those pages joined with a blank line: use it when you just need the
  words.
- With `rich_layout_recognition` the page text carries layout markers:
  `<|ref|>label<|/ref|><|det|>[[x1, y1, x2, y2]]<|/det|>`, coordinates
  normalized to 0-1000. Keep them if you are rebuilding a layout, strip them
  before feeding the text to another model.
- Pages that failed carry a non-`stop` `finish_reason`; re-run just those pages
  by splitting the source file rather than the whole document.

## asr

```
python3 scripts/ds.py asr voice-note.wav --json
```

Endpoint: `POST /v1/tools/asr`, timeout 600 s, retries 429/5xx twice.

| Flag | Default | Meaning |
| --- | --- | --- |
| `file` (positional) | required | audio file |
| `--json` | text | print one JSON object |

The service accepts 16-bit PCM WAV and Ogg Opus, up to 120 s and 8 MiB per
request. Longer recordings must be split first (`ffmpeg -f segment`), because
the limit is enforced server-side and the script does no local checking. An
error response says which limit was hit.

Response: `{"file": "voice-note.wav", "text": "transcript...", ...}` - the API
fields pass through, with `text` holding the transcript and `file` echoing the
local name.

## tts

```
python3 scripts/ds.py tts "Deploy finished. Two warnings." --output notice.wav
python3 scripts/ds.py tts "$(cat summary.md)" --voice tide --format pcm --json
```

Endpoint: `POST /v1/tools/tts`, timeout 600 s, no retries (not idempotent for
billing purposes). The response body is audio, not JSON.

| Flag | Default | Meaning |
| --- | --- | --- |
| `text` (positional) | required | what to speak |
| `--voice` | `stella` | `stella` (female) or `tide` (male) |
| `--format` | `wav` | `wav` or `pcm` (raw 16-bit little-endian) |
| `--output` | `<out-dir>/tts-<timestamp>.<format>` | file to write |
| `--no-filter-markdown` | off | speak Markdown markers instead of stripping them |
| `--json` | text | print one JSON object |

Response: `{"path": "out/tts-20260211-101500.wav", "bytes": 184320, "format": "wav", "voice_id": "stella"}`.
The output directory is `--out-dir`, else `$DEEPSEEK_OUT_DIR`, else `./out`
beside the skill. Report the path to the user; the audio is a file, never
stdout.

If the endpoint answers with a JSON document, that is an error and the script
raises it as such instead of writing a broken audio file.

## Prices

| Call | Price |
| --- | --- |
| `ocr` | CNY 1.5 per 1000 pages |
| `asr` | CNY 0.39 per audio hour |
| `tts` | CNY 1.5 per 10000 characters |
| `upload` | no separate charge; `chat` bills the tokens it reads |

Rates are limited-time and set by DeepSeek. Transcribing a two-hour interview is
cheap; re-running it because the first transcript was not saved is not. Save the
JSON you get back.
