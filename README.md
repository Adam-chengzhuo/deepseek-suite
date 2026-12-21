# deepseek-suite

[![CI](https://github.com/Adam-chengzhuo/deepseek-suite/actions/workflows/ci.yml/badge.svg)](https://github.com/Adam-chengzhuo/deepseek-suite/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[简体中文](#简体中文) · [English](#english)

## 简体中文

一个 Agent Skill，把 DeepSeek 的非模型工具包成脚本，让能跑 shell 的 agent 直接调用：网页搜索、网页抓取、OCR、语音转写、语音合成、余额查询。只有一个 Python 脚本，标准库实现，零依赖，不用安装。

这个 skill 只提供工具，不做推理：拿到搜索结果、网页正文、识别文本、转写或音频文件之后，怎么用由调用它的 agent 决定。

### 安装

把仓库放进你的 agent 的 skills 目录即可，不需要构建：

```bash
git clone git@github.com:Adam-chengzhuo/deepseek-suite.git \
  ~/.claude/skills/deepseek-suite          # Claude Code；pi 对应 ~/.pi/agent/skills/deepseek-suite
```

也可以直接用脚本，不装成 skill：

```bash
git clone git@github.com:Adam-chengzhuo/deepseek-suite.git && cd deepseek-suite
```

### 环境要求

Python 3.9 及以上，环境变量里有 `DEEPSEEK_API_KEY`，能访问 `https://api.deepseek.com`。没有别的依赖。

### 快速开始

```bash
export DEEPSEEK_API_KEY=...            # PowerShell: $env:DEEPSEEK_API_KEY = "..."
python3 scripts/ds.py balance          # 免费，用来验证 key、网络和余额
python3 scripts/ds.py search "deepseek api pricing" --json
```

### 命令

| 命令 | 作用 |
| --- | --- |
| `search` | 网页搜索，可选返回每个结果的整页正文 |
| `fetch` | 抓一个 URL，返回干净的 Markdown |
| `ocr` | 从 PDF、Office 文件或图片里取文字，按页返回 |
| `asr` | 音频转写为文字 |
| `tts` | 文字合成语音，落成音频文件 |
| `balance` | 查询余额与可用状态（免费） |

每个命令都能自解释：

```bash
python3 scripts/ds.py search --help
python3 scripts/ds.py ocr --help
```

### 输出约定

- 加 `--json` 时，stdout 只有一个 JSON 对象，不做别的输出。
- 不加 `--json` 时，stdout 是简短的人类可读文本。
- 失败时 stdout 保持为空，stderr 只有一行。
- 退出码：`0` 成功，`2` API 或网络错误，`3` 没设置 key，`64` 用法错误。
- 结果不做截断、也不做本地大小预检；`search`、`fetch`、`ocr`、`asr` 返回完整文本，输出太长就自己重定向到文件再按需读取。

### 环境变量

| 变量 | 作用 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 必填；作为 bearer token 发送，永不打印 |
| `DEEPSEEK_BASE_URL` | API 根地址，默认 `https://api.deepseek.com` |
| `DEEPSEEK_OUT_DIR` | `tts` 音频输出目录，默认脚本旁的 `./out` |

### 文档

`SKILL.md` 是 agent 先加载的入口；`references/` 是按需打开的细节：`tools.md`、`media.md`、`troubleshooting.md`。

### 目录结构

```
SKILL.md                 面向 agent 的入口与路由表
references/              分主题细节，按需加载
scripts/ds.py            CLI：参数解析、分派、退出码
scripts/ds_api.py        每个子命令一个函数
scripts/ds_http.py       传输、重试、错误映射
scripts/ds_multipart.py  multipart/form-data 编码
scripts/ds_render.py     人类可读渲染
scripts/ds_errors.py     错误类型与退出码
tests/test_ds.py         离线测试，不联网
tests/test_bench.py      评测框架的离线测试
bench/                   手动运行的检索保真度评测（不在 CI 里跑）
.github/workflows/ci.yml lint + 格式 + 测试，Python 3.9 与 3.12
```

### 开发

```bash
python3 -m pytest -q      # 离线测试，不需要 key
ruff check .              # 静态检查
ruff format --check .     # 格式检查
```

### 价格

搜索与抓取每 1000 次成功请求 CNY 5，OCR 每 1000 页 CNY 1.5，ASR 每小时音频 CNY 0.39，TTS 每 1 万字符 CNY 1.5（工具与媒体价格为限时价），`balance` 免费。价格由 DeepSeek 制定并可能调整。

### 许可证

MIT，见 [LICENSE](LICENSE)。

---

## English

An Agent Skill that wraps DeepSeek's non-model tools as a script a shell-capable
agent calls directly: web search, fetch, OCR, ASR, TTS and balance. One Python
script, standard library only, no install step.

The skill ships tools only. Reasoning stays with the agent that calls it: what
to do with the search hits, page text, recognized text, transcript or audio file
is that agent's call.

### Install

Drop the repo into your agent's skills directory - there is nothing to build:

```bash
git clone git@github.com:Adam-chengzhuo/deepseek-suite.git \
  ~/.claude/skills/deepseek-suite          # Claude Code; pi uses ~/.pi/agent/skills/deepseek-suite
```

Or just use the script without installing it as a skill:

```bash
git clone git@github.com:Adam-chengzhuo/deepseek-suite.git && cd deepseek-suite
```

### Requirements

Python 3.9 or newer, `DEEPSEEK_API_KEY` in the environment, and network access
to `https://api.deepseek.com`. Nothing else - no packages to install.

### Quick start

```bash
export DEEPSEEK_API_KEY=...            # PowerShell: $env:DEEPSEEK_API_KEY = "..."
python3 scripts/ds.py balance          # free, confirms key, network and credit
python3 scripts/ds.py search "deepseek api pricing" --json
```

### Commands

| Command | What it does |
| --- | --- |
| `search` | ranked web results, optionally with full page text |
| `fetch` | one URL as clean Markdown |
| `ocr` | text out of a PDF, Office file or image, page by page |
| `asr` | transcript of an audio file |
| `tts` | speech from text, written to a file |
| `balance` | credit and availability (free) |

Each one documents itself:

```bash
python3 scripts/ds.py search --help
python3 scripts/ds.py ocr --help
```

### Output contract

- `--json` prints exactly one JSON object on stdout, nothing else.
- Without `--json`, stdout holds a short text rendering.
- On failure stdout stays empty and stderr gets one line.
- Exit codes: `0` ok, `2` API or network error, `3` missing key, `64` bad usage.
- Results are never truncated or size-checked locally; `search`, `fetch`, `ocr`
  and `asr` return the whole text, so redirect long output to a file.

### Environment variables

| Variable | Purpose |
| --- | --- |
| `DEEPSEEK_API_KEY` | required; sent as a bearer token, never printed |
| `DEEPSEEK_BASE_URL` | API root, default `https://api.deepseek.com` |
| `DEEPSEEK_OUT_DIR` | where `tts` writes audio, default `./out` beside the skill |

### Documentation

`SKILL.md` is what an agent loads first; `references/` holds detail opened only
when a task needs it: `tools.md`, `media.md`, `troubleshooting.md`.

### Layout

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
tests/test_bench.py      offline tests for the bench harness
bench/                   manual-run retrieval-fidelity bench (not run in CI)
.github/workflows/ci.yml lint + format + tests on Python 3.9 and 3.12
```

### Development

```bash
python3 -m pytest -q      # offline tests, no key needed
ruff check .              # lint
ruff format --check .     # formatting
```

### Prices

Search and fetch CNY 5 per 1000 successful requests, OCR CNY 1.5 per 1000 pages,
ASR CNY 0.39 per audio hour, TTS CNY 1.5 per 10000 characters (tool and media
rates are limited-time), `balance` free. Rates can change.

### License

MIT, see [LICENSE](LICENSE).

---

## Bench (development only)

`bench/` 是一个手动运行的检索保真度评测，只衡量四件事：前 N 条 `search` 命中里是否出现权威域名（`auth_top5`）、正确数值是否出现在命中摘要里（`snippet_recall`）、是否出现在实际抓取的页面正文里（`page_recall`）、以及 `fetch` 直接失败的比例（`fetch_error_rate`）。它只评价“有没有找到该找的那一页、数值有没有原样带出来”，**不判断医学或科学结论是否正确**；失败时抓取的页面缓存在 `./out/bench/<case>/`，可以自己打开核对。跑一次会用掉真实额度：20 个用例默认约 0.20 CNY（搜索与抓取每次成功请求各 0.005 CNY）。命令：

```bash
python3 bench/run.py                     # 只列出用例和预估花费，不发请求，退出码 0
python3 bench/run.py --live --limit 3 --json
python3 bench/run.py --live --report out/scorecard.md
```

`bench/` is a manual-run retrieval-fidelity bench: it scores whether an authoritative domain appears in the top N `search` hits (`auth_top5`), whether the gold value is present in the hit snippets (`snippet_recall`), whether it survives into the text of a fetched page (`page_recall`), and how often `fetch` fails outright (`fetch_error_rate`). It judges retrieval fidelity only - the right page found and the value carried through unaltered - and never whether the medical or scientific claim is correct; fetched pages are cached under `./out/bench/<case>/` so a human can check any failure by reading the file. A run spends real credit (about 0.20 CNY for the 20 cases, at 0.005 CNY per successful search and per successful fetch), and without `--live` the bench only lists the cases and the estimate without calling the API. Nothing here runs in CI; `bench/run.py --help` lists the filters (`--case`, `--tag`, `--limit`), `--top`, `--fetch-per-case`, `--json`, `--report` and `--out-dir`.
