<div align="center">
  
 <img width="220" alt="AI Prompt Studio animated logo" src="assets/icon/ia-prompt-studio-v2.svg">

 <h1>AI Prompt Studio<br></h1>
 
 <img width="180" src="assets/badge/in-development-animated-v3.svg"><br>
 <img width="450" src="assets/badge/ia-prompt-studio-badges-v5.png">
 <img src="assets/github-animated-divider-v3.svg" width="100%" alt="Animated divider">
 
 <a href="https://github.com/lianeheidemann/ai-prompt-studio/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/lianeheidemann/ai-prompt-studio/actions/workflows/tests.yml/badge.svg"></a> <a href="https://github.com/lianeheidemann/ai-prompt-studio/actions/workflows/readme-sync.yml"><img alt="Sync README with code changes" src="https://github.com/lianeheidemann/ai-prompt-studio/actions/workflows/readme-sync.yml/badge.svg"></a><br>

</div>

[English](README.md) · [Português (Brasil)](README.pt-BR.md)

**Live demo:** [ai-prompt-studio-av25.onrender.com](https://ai-prompt-studio-av25.onrender.com)

> A lightweight web workspace for AI-assisted tasks with Google Gemini. The interface is in Portuguese (pt-BR) only.

---

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/interface/interface-dark.jpg">
  <source media="(prefers-color-scheme: light)" srcset="./assets/interface/interface-light.jpg">
  <img width="100%" alt="AI Prompt Studio interface" src="./assets/interface/interface-light.jpg">
</picture>

<details>
<summary>See the interface in the other theme</summary>
<br>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/interface/interface-light.jpg">
  <source media="(prefers-color-scheme: light)" srcset="./assets/interface/interface-dark.jpg">
  <img width="100%" alt="AI Prompt Studio interface in the other theme" src="./assets/interface/interface-dark.jpg">
</picture>
</details>

## Features

- **Six workflows**: summarize, translate, analyze, generate code, improve text, and brainstorm ideas.
- **Two modes**: a single task, or a continuous conversation that keeps context.
- **Two models**: Gemini 3.5 Flash or Gemini Flash Lite.
- **Token panel**: shows the tokens spent on each message and the total across all users.
- **Private history**: stored only in the browser, with JSON export. The server keeps no messages.
- **Cost and abuse limits**: output caps per workflow, lighter reasoning for simple tasks, rate limiting per IP, and an optional daily budget.

## Run locally

Requires Python 3.10+ and a [Gemini API key](https://ai.google.dev/).

```bash
git clone https://github.com/lianeheidemann/ai-prompt-studio.git
cd ai-prompt-studio
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env             # Windows: Copy-Item .env.example .env
```

Set `GEMINI_API_KEY` in `.env`, then run `python code/app.py` and open http://127.0.0.1:5000.

## Deploy on Render

In the [Render Dashboard](https://dashboard.render.com/), choose **New > Blueprint**, connect this repository, and enter `GEMINI_API_KEY` when asked. `render.yaml` already configures the server and the proxy. Every push to the connected branch redeploys.

## Configuration

All variables are listed with comments in `.env.example`. The main ones:

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | — | Gemini API key (required) |
| `GEMINI_MODEL` | gemini-3.5-flash-lite | Default model; must be one of the two offered |
| `GEMINI_MAX_OUTPUT_TOKENS` | 0 | Global cap on tokens per response; 0 keeps each workflow's own cap |
| `GEMINI_REDUCE_THINKING` | True | Lighter reasoning for simple workflows |
| `GEMINI_TIMEOUT_SECONDS` | 60 | Max time per Gemini call |
| `DAILY_REQUEST_BUDGET` / `DAILY_TOKEN_BUDGET` | 0 | Daily cap across all users; 0 disables |
| `GEMINI_FLASH_DAILY_REQUESTS` / `GEMINI_FLASH_DAILY_TOKENS` | 0 | Daily cap for Gemini 3.6 Flash (from your AI Studio rate limits); 0 disables |
| `GEMINI_FLASH_LITE_DAILY_REQUESTS` / `GEMINI_FLASH_LITE_DAILY_TOKENS` | 0 | Daily cap for Gemini 3.5 Flash-Lite; 0 disables |
| `RATE_LIMIT_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` | 10 / 60 | Requests allowed per IP in each window |
| `TRUSTED_PROXY_COUNT` | 0 | Proxies in front of the app (1 on Render) |
| `MAX_PROMPT_LENGTH` | 10000 | Max characters per message |
| `MAX_CONTEXT_MESSAGES` / `MAX_CONTEXT_CHARS` | 12 / 30000 | Conversation context sent to the model |

Counters and limits live in memory and reset when the server restarts.

## Project structure

| Path | Contents |
|---|---|
| `code/app.py` | Flask routes, validation, and limits |
| `code/config.py` | Settings read from the environment |
| `code/services/gemini_service.py` | Gemini integration |
| `code/templates/`, `code/static/` | Interface and browser logic |
| `code/tests/` | Python and JavaScript tests |
| `code/scripts/` | Manual tool that measures conversation tokens with the real API |
| `assets/` | Images used by the app and this README |
| `AGENTS.md` | Rules for AI agents, including fixed token-spending rules |

## Tests

```bash
cd code && python -m unittest discover -s tests -v && cd ..
node --test code/tests/*.mjs
```

The tests mock every Gemini call. New tests must do the same, because CI runs with a real key.

---

<p align="center">Developed by <strong>Liane Heidemann</strong></p>
