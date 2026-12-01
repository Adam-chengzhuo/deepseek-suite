---
name: deepseek-suite
description: Call DeepSeek's hosted APIs from the shell - chat with live web search, web search, read a URL, OCR of a PDF or image, transcribe audio, text to speech, file Q&A, and balance checks. Use when a task needs current web information, the text of a page, text out of a scanned document, a transcript of a voice note, generated speech, vision on an image, or a long-context second opinion.
license: MIT
compatibility: Needs python3.9+ and DEEPSEEK_API_KEY. Network access to api.deepseek.com at run time.
metadata:
  version: "1.0.0"
allowed-tools: Bash Read Write
---

# DeepSeek Suite

DeepSeek's app suite behind one zero-dependency Python script: chat with live
web search, search, fetch, OCR, ASR, TTS, uploads and balance. Every command
runs from this skill directory, `python3 scripts/ds.py <command> ...` (plain
`python` on Windows), and prints either a short text result or, with `--json`,
one JSON object on stdout.

## Route the need to a command

| Need | Command | Read first |
| --- | --- | --- |
| An answer that must be current, with citations | `chat` | [chat](references/chat.md) |
| Ranked links and snippets for a query | `search` | [tools](references/tools.md) |
| The readable text of one page | `fetch` | [tools](references/tools.md) |
| Text out of a scanned PDF, Office file or image | `ocr` | [media](references/media.md) |
| A transcript of an audio file | `asr` | [media](references/media.md) |
| Speech from text | `tts` | [media](references/media.md) |
| Questions about a local document | `upload`, then `chat --file-id` | [chat](references/chat.md) |
| Whether the key still has credit | `balance` | [troubleshooting](references/troubleshooting.md) |
| A call failed or printed exit 2/3/64 | - | [troubleshooting](references/troubleshooting.md) |

## Rules

1. **The key is read from `DEEPSEEK_API_KEY` only.** Never put a key on a
   command line, in a file of this repo, in a report, or in a log line. If the
   variable is unset the script exits 3 and prints nothing else; ask the user to
   export it rather than inventing a key.
2. **Know which stream carries what.** With `--json`, stdout holds exactly one
   JSON object and nothing else; without it, stdout holds a short human
   rendering. Failures are always a single line on stderr. Parse stdout, quote
   stderr to the user.
3. **Results come back whole.** Answer text, page text, transcripts and search
   content are never clipped by the script, and no local size or length check
   runs before a request. If a result is large for your context, that is your
   call: read it in pieces with `grep`/`head`, keep it in a file, or pass the
   path along - do not add a `--max-chars` style hack.
4. **Exit codes are the contract:** `0` ok, `2` API or network error, `3`
   missing key, `64` bad usage (including a missing input file). Non-zero means
   nothing usable was printed to stdout.
5. **Every paid call costs money.** Current list prices: search and fetch CNY 5
   per 1000 successful requests, OCR CNY 1.5 per 1000 pages, ASR CNY 0.39 per
   audio hour, TTS CNY 1.5 per 10000 characters (the tool and media rates are
   limited-time), and `chat` is billed per token at the model's published rate.
   `balance` is free. Ask one good question instead of looping calls, and do not
   re-run a call just to see the same answer again.
6. **Open a reference only when its detail is needed.** This page is enough to
   pick a command; the reference files carry the full flag tables, response
   fields, prices and the error table. The script explains itself with
   `python3 scripts/ds.py <command> --help`.
