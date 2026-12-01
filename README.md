# deepseek-suite

[简体中文](#简体中文) · [English](#english)

## 简体中文

一个 Agent Skill，让能跑 shell 的 agent 直接用上 DeepSeek 的托管 API：带联网搜索的对话、网页搜索、网页抓取、OCR、语音转写、语音合成、文件问答和余额查询。只有一个 Python 脚本，标准库实现，零依赖，不用安装。

### 环境要求

Python 3.9 及以上，环境变量里有 `DEEPSEEK_API_KEY`，能访问 `https://api.deepseek.com`。没有别的依赖。

### 快速开始

```bash
export DEEPSEEK_API_KEY=...            # PowerShell: $env:DEEPSEEK_API_KEY = "..."
python3 scripts/ds.py balance          # 免费，用来验证 key、网络和余额
python3 scripts/ds.py chat "本周欧盟 AI 法案有什么变化？" --json
```

### 命令

| 命令 | 作用 |
| --- | --- |
| `chat` | 模型问答，可选思考模式、联网搜索、读网页、看图、读已上传文件 |
| `search` | 网页搜索，可选返回每个结果的整页正文 |
| `fetch` | 抓一个 URL，返回干净的 Markdown |
| `upload` | 上传文档，拿到供 `chat --file-id` 使用的 `file_id` |
| `ocr` | 从 PDF、Office 文件或图片里取文字，按页返回 |
| `asr` | 音频转写为文字 |
| `tts` | 文字合成语音，落成音频文件 |
| `balance` | 查询余额与可用状态（免费） |

每个命令都能自解释：

```bash
python3 scripts/ds.py chat --help
python3 scripts/ds.py ocr --help
```

### 输出约定

- 加 `--json` 时，stdout 只有一个 JSON 对象，不做别的输出。
- 不加 `--json` 时，stdout 是简短的人类可读文本。
- 失败时 stdout 保持为空，stderr 只有一行。
- 退出码：`0` 成功，`2` API 或网络错误，`3` 没设置 key，`64` 用法错误。
- 结果不做截断、也不做本地大小预检；`chat`、`fetch`、`ocr`、`asr` 返回完整文本，输出太长就自己重定向到文件再按需读取。

### 环境变量

| 变量 | 作用 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 必填；作为 bearer token 发送，永不打印 |
| `DEEPSEEK_BASE_URL` | API 根地址，默认 `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | `chat` 默认模型，默认 `deepseek-flash` |
| `DEEPSEEK_OUT_DIR` | `tts` 音频输出目录，默认脚本旁的 `./out` |

### 文档

`SKILL.md` 是 agent 先加载的入口；`references/` 是按需打开的细节：`chat.md`、`tools.md`、`media.md`、`troubleshooting.md`。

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
```

### 开发

```bash
python3 -m pytest -q      # 23 项离线测试，不需要 key
ruff check .              # 静态检查
ruff format --check .     # 格式检查
```

### 价格

搜索与抓取每 1000 次成功请求 CNY 5，OCR 每 1000 页 CNY 1.5，ASR 每小时音频 CNY 0.39，TTS 每 1 万字符 CNY 1.5（工具与媒体价格为限时价），`chat` 按 token 计费，`balance` 免费。价格由 DeepSeek 制定并可能调整。

### 许可证

MIT，见 [LICENSE](LICENSE)。

---

## English

An Agent Skill that gives a shell-capable agent DeepSeek's hosted APIs: chat
with live web search, web search, fetch, OCR, ASR, TTS, file uploads and
balance. One Python script, standard library only, no install step.

### Requirements

Python 3.9 or newer, `DEEPSEEK_API_KEY` in the environment, and network access
to `https://api.deepseek.com`. Nothing else - no packages to install.

### Quick start

```bash
export DEEPSEEK_API_KEY=...            # PowerShell: $env:DEEPSEEK_API_KEY = "..."
python3 scripts/ds.py balance          # free, confirms key, network and credit
python3 scripts/ds.py chat "what changed in the EU AI Act this week?" --json
```

### Commands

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

### Output contract

- `--json` prints exactly one JSON object on stdout, nothing else.
- Without `--json`, stdout holds a short text rendering.
- On failure stdout stays empty and stderr gets one line.
- Exit codes: `0` ok, `2` API or network error, `3` missing key, `64` bad usage.
- Results are never truncated or size-checked locally; `chat`, `fetch`, `ocr`
  and `asr` return the whole text, so redirect long output to a file.

### Environment variables

| Variable | Purpose |
| --- | --- |
| `DEEPSEEK_API_KEY` | required; sent as a bearer token, never printed |
| `DEEPSEEK_BASE_URL` | API root, default `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | default `chat` model, default `deepseek-flash` |
| `DEEPSEEK_OUT_DIR` | where `tts` writes audio, default `./out` beside the skill |

### Documentation

`SKILL.md` is what an agent loads first; `references/` holds detail opened only
when a task needs it: `chat.md`, `tools.md`, `media.md`, `troubleshooting.md`.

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
```

### Development

```bash
python3 -m pytest -q      # 23 offline tests, no key needed
ruff check .              # lint
ruff format --check .     # formatting
```

### Prices

Search and fetch CNY 5 per 1000 successful requests, OCR CNY 1.5 per 1000 pages,
ASR CNY 0.39 per audio hour, TTS CNY 1.5 per 10000 characters (tool and media
rates are limited-time), `chat` per token, `balance` free. Rates can change.

### License

MIT, see [LICENSE](LICENSE).
