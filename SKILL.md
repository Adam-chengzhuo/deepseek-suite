---
name: deepseek-suite
description: Lets a shell-capable agent call DeepSeek's hosted tools - web search, reading a URL, OCR of a PDF or image, transcribing audio, text to speech, and balance checks. Use when a task needs current web information, the text of a page, text out of a scanned document, a transcript of a voice note, generated speech, or a look at the remaining credit. Provides tools only - reasoning and answers stay with the agent that calls it.
license: MIT
compatibility: Needs python3.9+ and DEEPSEEK_API_KEY. Network access to api.deepseek.com at run time.
metadata:
  version: "2.0.0"
allowed-tools: Bash Read Write
---

# DeepSeek Suite

DeepSeek's hosted tools behind one zero-dependency Python script: search, fetch,
OCR, ASR, TTS and balance. Every command runs from this skill directory,
`python3 scripts/ds.py <command> ...` (plain `python` on Windows), and prints
either a short text result or, with `--json`, one JSON object on stdout.

**This skill ships tools only.** It does not answer questions, reason about the
material or write prose for the user: the agent calling it does that, using the
search hits, page text, recognized text, transcript or audio file it gets back.

## Route the need to a command

| Need | Command | Read first |
| --- | --- | --- |
| Ranked links and snippets for a query | `search` (snippets first, no `--need-content`) | [tools](references/tools.md) |
| The readable text of one page | `fetch` (redirect to a file, then read selectively) | [tools](references/tools.md) |
| Text out of a scanned PDF, Office file or image | `ocr` | [media](references/media.md) |
| A transcript of an audio file | `asr` | [media](references/media.md) |
| Speech from text, as an audio file | `tts` | [media](references/media.md) |
| Whether the key still has credit | `balance` | [troubleshooting](references/troubleshooting.md) |
| A call failed or printed exit 2/3/64 | - | [troubleshooting](references/troubleshooting.md) |

## The canonical data-query run

A current-facts question normally takes exactly these three commands, and rule 3
below explains why each step stays small: judge cheap hits, save the one page you
chose to a file, then pull only the excerpts you need out of that file.

```bash
python3 scripts/ds.py search "your question" --count 5            # judge hits
python3 scripts/ds.py fetch https://chosen.example/page --json > out/page.json
grep -o ".\{0,80\}keyword.\{0,80\}" out/page.json                 # pull excerpts
```

## Rules

1. **The key is read from `DEEPSEEK_API_KEY` only.** Never put a key on a
   command line, in a file of this repo, in a report, or in a log line. If the
   variable is unset the script exits 3 and prints nothing else; ask the user to
   export it rather than inventing a key.
2. **Know which stream carries what.** With `--json`, stdout holds exactly one
   JSON object and nothing else; without it, stdout holds a short human
   rendering. Failures are always a single line on stderr. Parse stdout, quote
   stderr to the user.
3. **Results come back whole - keeping your context small is your job.** The
   script never clips anything and runs no size or length check; do not add a
   `--max-chars` style hack. Instead follow this discipline on every call:
   - **Snippets first.** Run `search` without `--need-content`, judge the hits
     from titles and snippets, then `fetch` only the one or two pages you
     actually need. Use `--need-content` only when you must compare many pages
     in a single call, and treat its output as a file, not as reading material.
   - **Big output goes to a file, always.** Redirect `fetch`, `ocr`, `asr` and
     any `--need-content` search to a file (`... --json > out/page.json`), then
     pull only what you need with `grep`/`head`/`jq`-style reads or a file tool.
     Never paste a whole page or transcript into the conversation when a
     targeted excerpt answers the question.
   - **One good call beats three.** Decide what is missing before calling
     again; do not re-fetch a page you already saved.
4. **Exit codes are the contract:** `0` ok, `2` API or network error, `3`
   missing key, `64` bad usage (including a missing input file). Non-zero means
   nothing usable was printed to stdout.
5. **Every paid call costs money.** Current list prices: search and fetch CNY 5
   per 1000 successful requests, OCR CNY 1.5 per 1000 pages, ASR CNY 0.39 per
   audio hour, TTS CNY 1.5 per 10000 characters (these rates are limited-time).
   `balance` is free. Ask one good question instead of looping calls, and do not
   re-run a call just to see the same result again.
6. **Open a reference only when its detail is needed.** This page is enough to
   pick a command; the reference files carry the full flag tables, response
   fields, prices and the error table. The script explains itself with
   `python3 scripts/ds.py <command> --help`.
