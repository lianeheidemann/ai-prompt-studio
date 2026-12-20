<div align="center">
  <img width="110" alt="AI Prompt Studio animated logo" src="./assets/icon/logo-robo-giro-horizontal-3d.svg?v=2">

  <h1>
    AI Prompt Studio<br>
  </h1>

 <img width="450" src="assets/badge/ia-prompt-studio-badges-v5.png">
 <img src="assets/github-animated-divider-v3.svg" width="100%" alt="Animated divider">

<div></div>
  <p>
    <a href="https://github.com/lianeheidemann/ai-prompt-studio/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/lianeheidemann/ai-prompt-studio/actions/workflows/tests.yml/badge.svg"></a>
    <a href="https://github.com/lianeheidemann/ai-prompt-studio/actions/workflows/readme-sync.yml"><img alt="Sync README with code changes" src="https://github.com/lianeheidemann/ai-prompt-studio/actions/workflows/readme-sync.yml/badge.svg"></a>
  </p>
</div>

[English](README.md) · [Português (Brasil)](README.pt-BR.md)

**Demonstração:** [ai-prompt-studio-av25.onrender.com](https://ai-prompt-studio-av25.onrender.com)

Aplicação web responsiva criada para explorar a integração de LLMs, o consumo de tokens, a engenharia de prompts e os custos de aplicações conversacionais, utilizando Python, Flask e API Gemini.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/interface/interface-dark.jpg">
  <source media="(prefers-color-scheme: light)" srcset="./assets/interface/interface-light.jpg">
  <img width="100%" alt="Interface do AI Prompt Studio" src="./assets/interface/interface-light.jpg">
</picture>

<details>
<summary>Ver a interface no outro tema</summary>
<br>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/interface/interface-light.jpg">
  <source media="(prefers-color-scheme: light)" srcset="./assets/interface/interface-dark.jpg">
  <img width="100%" alt="Interface do AI Prompt Studio no outro tema" src="./assets/interface/interface-dark.jpg">
</picture>
</details>

## Funcionalidades

- **Seis fluxos**: resumir, traduzir, analisar, gerar código, melhorar texto e gerar ideias.
- **Dois modos**: tarefa única ou conversa contínua, que mantém o contexto.
- **Dois modelos**: Gemini 3.5 Flash ou Gemini Flash Lite.
- **Painel de tokens**: mostra os tokens gastos em cada mensagem e o total de todos os usuários.
- **Histórico privado**: fica só no navegador, com exportação em JSON. O servidor não guarda mensagens.
- **Limites de custo e abuso**: teto de saída por fluxo, raciocínio reduzido em tarefas simples, limite de solicitações por IP e teto diário opcional.

## Rodar localmente

Requer Python 3.10+ e uma [chave da API do Gemini](https://ai.google.dev/).

```bash
git clone https://github.com/lianeheidemann/ai-prompt-studio.git
cd ai-prompt-studio
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env             # Windows: Copy-Item .env.example .env
```

Preencha `GEMINI_API_KEY` no `.env`, rode `python code/app.py` e abra http://127.0.0.1:5000.

## Publicar no Render

No [Render Dashboard](https://dashboard.render.com/), escolha **New > Blueprint**, conecte este repositório e informe `GEMINI_API_KEY` quando solicitado. O `render.yaml` já configura o servidor e o proxy. Cada push na branch conectada publica de novo.

## Configuração

Todas as variáveis estão comentadas no `.env.example`. As principais:

| Variável | Padrão | Finalidade |
|---|---|---|
| `GEMINI_API_KEY` | — | Chave da API do Gemini (obrigatória) |
| `GEMINI_MODEL` | gemini-3.5-flash-lite | Modelo padrão; precisa ser um dos dois oferecidos |
| `GEMINI_MAX_OUTPUT_TOKENS` | 0 | Teto global de tokens por resposta; 0 mantém o teto de cada fluxo |
| `GEMINI_REDUCE_THINKING` | True | Raciocínio reduzido nos fluxos simples |
| `GEMINI_TIMEOUT_SECONDS` | 60 | Tempo máximo por chamada ao Gemini |
| `DAILY_REQUEST_BUDGET` / `DAILY_TOKEN_BUDGET` | 0 | Teto diário somando todos os usuários; 0 desativa |
| `GEMINI_FLASH_DAILY_REQUESTS` / `GEMINI_FLASH_DAILY_TOKENS` | 0 | Limite diário do Gemini 3.6 Flash (valores do AI Studio); 0 desativa |
| `GEMINI_FLASH_LITE_DAILY_REQUESTS` / `GEMINI_FLASH_LITE_DAILY_TOKENS` | 0 | Limite diário do Gemini 3.5 Flash-Lite; 0 desativa |
| `RATE_LIMIT_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` | 10 / 60 | Solicitações permitidas por IP em cada intervalo |
| `TRUSTED_PROXY_COUNT` | 0 | Proxies na frente do app (1 no Render) |
| `MAX_PROMPT_LENGTH` | 10000 | Máximo de caracteres por mensagem |
| `MAX_CONTEXT_MESSAGES` / `MAX_CONTEXT_CHARS` | 12 / 30000 | Contexto da conversa enviado ao modelo |

Contadores e limites ficam em memória e zeram quando o servidor reinicia.

## Estrutura

| Caminho | Conteúdo |
|---|---|
| `code/app.py` | Rotas Flask, validação e limites |
| `code/config.py` | Configurações lidas do ambiente |
| `code/services/gemini_service.py` | Integração com o Gemini |
| `code/templates/`, `code/static/` | Interface e lógica do navegador |
| `code/tests/` | Testes em Python e JavaScript |
| `code/scripts/` | Ferramenta manual que mede tokens da conversa com a API real |
| `assets/` | Imagens usadas pelo app e por este README |
| `AGENTS.md` | Regras para agentes de IA, incluindo regras fixas de gasto de tokens |

## Testes

```bash
cd code && python -m unittest discover -s tests -v && cd ..
node --test code/tests/*.mjs
```

Os testes simulam todas as chamadas ao Gemini. Testes novos devem fazer o mesmo, porque o CI roda com uma chave real.

---

<p align="center">Desenvolvedora: <strong>Liane Heidemann</strong></p>
