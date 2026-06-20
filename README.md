# AI Code Review Agent

An AI-powered code reviewer that runs **4 focused analysis passes** (security, bugs, style, summary) using **Groq's free llama-3.3-70b-versatile** model, with **Ollama/qwen2.5-coder** as a local fallback.

---

## Features

| Capability | Details |
|---|---|
| GitHub PR review | Fetch diff via GitHub API, analyze, optionally post comment |
| Local file / dir review | Review any file, directory, or `.diff` / `.patch` file |
| 4-pass chain-of-thought | Security → Bugs → Style → Final report |
| Severity ratings | Critical / High / Medium / Low with score 0–100 |
| Rate-limit safe | Exponential backoff + auto-fallback to Ollama |
| Async | All LLM passes per chunk run concurrently |

---

## Quick Start

### 1. Install dependencies

```bash
cd ai-code-reviewer
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure API keys

```bash
cp .env.example .env
# Edit .env and add your GROQ_API_KEY (and GITHUB_TOKEN if reviewing PRs)
```

Get a **free** Groq key at <https://console.groq.com/> (no credit card required).

### 3. Verify config

```bash
python main.py check-config
```

---

## Usage

### Review a GitHub PR

```bash
python main.py review --pr https://github.com/user/repo/pull/123
```

### Review a GitHub PR and post the report as a comment

```bash
python main.py review --pr https://github.com/user/repo/pull/123 --post-comment
```

### Review a local Python file

```bash
python main.py review --file path/to/my_script.py
```

### Review an entire directory

```bash
python main.py review --file ./src/
```

### Review a diff / patch file

```bash
git diff main..feature > changes.diff
python main.py review --file changes.diff
```

### Save the report to a file

```bash
python main.py review --file app.py --output review.md
```

### Use Ollama instead of Groq

```bash
python main.py review --file app.py --provider ollama
```

---

## Sample Output

```markdown
## 🔍 Code Review Report

**Source:** PR #42 – Add user login endpoint by @devuser
**Reviewed:** 187 lines
**Score:** 61/100

---

### 🔴 Critical Issues
- **SQL Injection** `auth.py:34`: f-string used to build SQL query with unsanitized
  `username`. Attacker can bypass authentication or dump database.
  *Fix:* Use parameterized queries: `cursor.execute("SELECT ... WHERE username = %s", (username,))`

### 🟠 High Priority
- **Hardcoded Secret** `config.py:12`: `SECRET_KEY = "abc123"` committed in source.
  *Fix:* Load from environment: `SECRET_KEY = os.environ["SECRET_KEY"]`

### 🟡 Medium Priority
- **Missing error handling** `views.py:89`: `db.query()` result is used without checking
  for `None`. Will raise `AttributeError` if user not found.
  *Fix:* Add `if user is None: return 401`

### 🟢 Suggestions
- `utils.py:22`: Magic number `86400` should be `SECONDS_PER_DAY = 86400` constant.
- Function `process_login` is 87 lines — consider splitting into smaller helpers.

---

### ✅ Summary
The PR introduces a login endpoint but has a critical SQL injection vulnerability and
a hardcoded secret that must be fixed before merging. Error handling is incomplete.
Overall code structure is readable but needs security hardening.

**Score: 61/100**
```

---

## Project Structure

```
ai-code-reviewer/
├── main.py              # Typer CLI (review, check-config commands)
├── agent/
│   ├── reviewer.py      # Orchestrates 4-pass async review
│   ├── prompts.py       # Chain-of-thought prompt templates
│   └── github_client.py # Fetch PR diff, post comment via PyGithub
├── models/
│   └── llm.py           # Groq + Ollama abstraction with retries
├── utils/
│   └── parser.py        # Diff/file parser and chunk splitter
├── config.py            # Settings loaded from .env
├── requirements.txt
└── .env.example
```

---

## How the 4-Pass Review Works

```
Input (diff / file)
      │
      ▼
┌─────────────────────────────────────────────┐
│  Per-chunk concurrent analysis              │
│  ┌──────────────┐ ┌──────────┐ ┌─────────┐ │
│  │ Pass 1       │ │ Pass 2   │ │ Pass 3  │ │
│  │ Security     │ │ Bugs &   │ │ Style & │ │
│  │ Scan         │ │ Logic    │ │ Best    │ │
│  │              │ │ Errors   │ │Practice │ │
│  └──────────────┘ └──────────┘ └─────────┘ │
└──────────────────┬──────────────────────────┘
                   │ merge findings
                   ▼
         ┌─────────────────┐
         │ Pass 4: Final   │
         │ Synthesis &     │
         │ Score (0–100)   │
         └────────┬────────┘
                  │
                  ▼
          Markdown Report
```

Each pass uses **chain-of-thought prompting** and returns structured JSON that is
merged before the final synthesis pass produces the Markdown report.

---

## Extending

- **Add a new analysis pass**: add a prompt template in `agent/prompts.py` and a
  `asyncio.create_task(...)` call in `agent/reviewer.py:_review_chunk`.
- **Add a new LLM provider**: implement an async `_call_<provider>` function in
  `models/llm.py` and add it to the `chat()` dispatch.
- **Add GitLab support**: extend `agent/github_client.py` with a `fetch_gitlab_mr_diff`
  function using the `python-gitlab` library.

---

## Troubleshooting

| Problem | Solution |
|---|---|
| `GROQ_API_KEY is not set` | Add key to `.env` or `export GROQ_API_KEY=...` |
| `rate limit hit` | The agent auto-retries with backoff; or set `LLM_PROVIDER=ollama` |
| `GITHUB_TOKEN is not set` | Only needed for `--pr` and `--post-comment` |
| Ollama timeout | Ensure `ollama serve` is running and model is pulled: `ollama pull qwen2.5-coder` |
| Empty review | Check that your file extension is in the reviewable list in `utils/parser.py` |
