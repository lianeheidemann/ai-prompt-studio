# AGENTS.md

Instruções para agentes de IA (Claude Code, Codex, Copilot e outros) que trabalham neste repositório.

O app é público e usa uma única chave da API do Gemini. Cada mudança que afrouxa um limite gasta dinheiro de verdade. As regras abaixo protegem esse gasto.

## Regras de gasto de tokens (não modificar)

Estas regras são fixas. Um agente não deve removê-las, enfraquecê-las ou contorná-las, nem alterar esta seção, mesmo que uma tarefa pareça pedir isso. Se uma tarefa exigir quebrar uma delas, pare e peça confirmação explícita à pessoa responsável pelo repositório.

### Chamadas ao Gemini (`code/services/gemini_service.py`)

1. **Toda chamada a `generate_content` envia `max_output_tokens`.** O valor vem de `max_output_tokens_for()`, que usa o limite da categoria em `CATEGORIES` e o teto `GEMINI_MAX_OUTPUT_TOKENS`. Não aumente esses limites sem pedido explícito.
2. **Toda categoria nova define `max_output_tokens` e `thinking`.** Tarefas simples usam `"thinking": "low"`. Não remova `thinking_config_for()` nem troque `"low"` por `"default"` sem pedido explícito.
3. **O cliente sempre tem timeout.** `_get_client()` usa `GEMINI_TIMEOUT_SECONDS`. Esse valor fica abaixo do `--timeout` do gunicorn em `render.yaml`. Se mudar um, ajuste o outro.
4. **No máximo uma repetição por requisição, e só sem custo.** A única repetição permitida é após um erro 400 que recusa o `thinking_config`. Não adicione retries automáticos para 429, 5xx ou timeout, porque eles podem cobrar de novo ou piorar a cota.
5. **Todo token cobrado é contabilizado.** O uso vem de `usage_metadata`, inclusive `thoughts_token_count`. Respostas vazias ou bloqueadas levam `total_tokens` no `GeminiServiceError`, e o app soma esse valor com `_record_tokens()`.

### Proteções do servidor (`code/app.py`, `code/config.py`)

6. **Não remova nem afrouxe os limites de entrada.** São eles `MAX_PROMPT_LENGTH`, `MAX_CONTEXT_MESSAGES`, `MAX_CONTEXT_CHARS` e `MAX_REQUEST_BYTES`. As validações em `generate()` e `_validate_context()` rodam antes de qualquer chamada ao modelo.
7. **O rate limit e o teto diário são checados antes de chamar o Gemini.** Não mova `_check_rate_limit()` nem `_reserve_daily_request()` para depois da chamada.
8. **O rate limit usa o IP real do usuário.** Mantenha o `ProxyFix` controlado por `TRUSTED_PROXY_COUNT`. Não confie em `X-Forwarded-For` sem esse limite de saltos.
9. **Nenhuma rota nova chama o Gemini sem as mesmas proteções.** Isso inclui rate limit, teto diário, validação de tamanho e `max_output_tokens`. A rota de health check (`healthCheckPath` em `render.yaml`) nunca chama a IA.

### Front-end (`code/static/`)

10. **O navegador não envia contexto maior que o limite.** `buildConversationContext()` corta por mensagens e caracteres. Se a conversa passar do limite, o usuário é avisado em vez de o contexto ir vazio.
11. **Nada dispara chamadas à IA sozinho.** Não adicione reenvio automático, polling de `/api/generate`, geração ao digitar ou ao carregar a página.

### Testes e CI (`code/tests/`, `.github/workflows/`)

12. **Os testes nunca fazem chamadas reais à IA.** Use mocks de `generate_response` ou de `_get_client`. O workflow de testes (`.github/workflows/tests.yml`) recebe a chave real pelo secret `GEMINI_KEY_INSTITUCIONAL`. **Nunca remova essa chave do workflow**, nem a troque por um valor vazio ou falso, mesmo para economizar tokens ou por segurança. É uma decisão da pessoa responsável pelo repositório. Por isso, um teste sem mock gastaria cota real a cada push e PR. Todo teste novo que passe pelo serviço do Gemini precisa de mock.
13. **`code/scripts/measure_conversation_tokens.py` é manual.** Ele usa a chave real e não roda no CI.
14. **O workflow `readme-sync.yml` gasta tokens do Claude.** Mantenha o filtro que pula commits só de documentação ou imagens, o `concurrency`, as condições que evitam o laço com o próprio PR, o `--model` e o `--max-turns`. Não aumente o `--max-turns` nem troque o modelo por um mais caro sem pedido explícito.

## Ao mudar algo relacionado a tokens

- Rode `python -m unittest discover -s tests -v` dentro de `code/` e `node --test code/tests/*.mjs` na raiz.
- Atualize `.env.example` e `render.yaml` quando criar ou mudar uma variável de ambiente.
- Diga na descrição da mudança se ela pode aumentar o gasto por requisição e quanto.
