# troubleshooting

Every failure is one line on stderr and an exit code. Nothing is printed to
stdout when a command fails, so a JSON parser will never see half a document.

## Exit codes

| Code | Meaning | What to do |
| --- | --- | --- |
| 0 | success | - |
| 2 | API or network error | read the stderr line; it keeps the server's wording |
| 3 | `DEEPSEEK_API_KEY` is not set | ask the user to export it; do not invent one |
| 64 | bad usage | wrong flag, unknown command, or a missing input file |

## HTTP status codes

| Status | Typical stderr line | Cause and fix |
| --- | --- | --- |
| 400 | `HTTP 400 invalid_request_error: ...` | malformed payload, e.g. a model that does not exist or an image the API cannot decode; the message names the field |
| 401 | `HTTP 401 authentication_error: ...` | key wrong, expired or revoked; the user must issue a new one |
| 402 | `HTTP 402 insufficient_balance: ...` | no credit; `balance` confirms it, the user has to top up |
| 404 | `HTTP 404 ...` | endpoint or `file_id` does not exist; re-run `upload` for a fresh id |
| 413 | `HTTP 413 ...` | the upload exceeded a server-side limit; split the file |
| 422 | `HTTP 422 ...` | an unprocessable input for that tool, e.g. audio in the wrong container |
| 429 | `HTTP 429 rate_limit: ...` | already retried twice with backoff for idempotent commands; wait, then try once |
| 5xx | `HTTP 503 ...` | server side; idempotent commands retried twice, `chat` did not, so re-running bills a fresh call |

A `network error calling <url>: ...` line means no HTTP response at all: DNS,
TLS, proxy or offline. Retrying is safe for `search`, `fetch`, `ocr`, `asr`,
`balance` and `upload`; for `chat` and `tts` decide first, because a retry after
a timeout may bill twice.

Two more failure shapes worth knowing:

- `error: <type>: <message>` with exit 2 - the API returned an error document
  inside a 200 response. Same handling as the matching status.
- `no choices in response: ...` - the chat endpoint answered without content;
  usually a malformed request, so re-read the flags rather than retrying.

## Setting the key

The variable is read once per process and never echoed. Session-scoped forms, in
order of preference:

```bash
# POSIX shells
export DEEPSEEK_API_KEY=...        # ask the user to paste it, or read it from their own store
# PowerShell
$env:DEEPSEEK_API_KEY = "..."
# cmd.exe
set DEEPSEEK_API_KEY=...
```

Ask the user to set it themselves in their own shell or secrets manager, and
avoid writing it into a file that gets committed. In a CI job it belongs in the
repository secrets, never in the workflow file.

Check without spending anything:

```
python3 scripts/ds.py balance
```

## Big outputs

The script never truncates. A long answer or a long page therefore produces a
long JSON object, so redirect it and work on the file:

```
python3 scripts/ds.py fetch https://example.com/long-report > page.json
grep -o '"(title|text)"' page.json      # or use jq / python -m json.tool
```

`Chat`, `fetch`, `ocr` and `asr` all keep the text under a single field
(`answer`, `text`, `text`, `text`), so `python3 -c "import json,sys;
print(json.load(sys.stdin)['text'])"` is enough to get at it.

## Files and cleanup

`tts` writes audio to `--out-dir`, else `$DEEPSEEK_OUT_DIR`, else `./out` beside
the skill; uploaded files live on the server until `--expires-hours` expires them
(default: never). Nothing else is written to disk, so cleaning up is deleting
the audio files you no longer need.

## Sanity checks

```
python3 scripts/ds.py --help                     # every subcommand documents itself
python3 scripts/ds.py balance --json             # key, network and credit in one free call
python3 -m pytest -q                             # offline test suite, no key needed
```

If `--help` works but any real command fails, the key, the network or the credit
is the problem - not the script. If `pytest` passes and a live call fails, the
error line from the API is the whole truth about why.
