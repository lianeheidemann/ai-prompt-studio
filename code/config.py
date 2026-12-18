"""Configurações centrais do AI Prompt Studio."""

import logging
import os

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class Config:
    """Configurações carregadas do ambiente."""

    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    # Modelos que o usuário pode escolher na interface. A chave é o nome do
    # modelo enviado à API do Gemini; o valor é o rótulo exibido na aba de
    # seleção. GEMINI_MODEL acima é o selecionado por padrão ao abrir a página.
    ALLOWED_GEMINI_MODELS: dict[str, str] = {
        "gemini-3.6-flash": "Gemini 3.6 Flash",
        "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite",
    }

    # Limite diário de cada modelo, somando todos os usuários; 0 desativa.
    # Use os valores do plano do projeto em aistudio.google.com/rate-limit:
    # o Google não publica esses números na documentação e eles valem por
    # projeto. Os contadores zeram à meia-noite do Pacífico, como o RPD do Google.
    MODEL_DAILY_LIMITS: dict[str, dict[str, int]] = {
        "gemini-3.6-flash": {
            "requests": int(os.getenv("GEMINI_FLASH_DAILY_REQUESTS", "0")),
            "tokens": int(os.getenv("GEMINI_FLASH_DAILY_TOKENS", "0")),
        },
        "gemini-3.5-flash-lite": {
            "requests": int(os.getenv("GEMINI_FLASH_LITE_DAILY_REQUESTS", "0")),
            "tokens": int(os.getenv("GEMINI_FLASH_LITE_DAILY_TOKENS", "0")),
        },
    }

    # Teto global de tokens de saída (inclui raciocínio). Cada categoria tem
    # o próprio limite em services/gemini_service.py; vale o menor dos dois.
    # 0 desativa o teto global e mantém só o limite da categoria.
    GEMINI_MAX_OUTPUT_TOKENS: int = int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "0"))
    # Reduz o raciocínio do modelo (tokens cobrados) em tarefas simples.
    GEMINI_REDUCE_THINKING: bool = os.getenv("GEMINI_REDUCE_THINKING", "True").lower() == "true"
    # Tempo máximo de uma chamada ao Gemini. Mantenha abaixo do --timeout do gunicorn.
    GEMINI_TIMEOUT_SECONDS: int = int(os.getenv("GEMINI_TIMEOUT_SECONDS", "60"))

    DEBUG: bool = os.getenv("FLASK_DEBUG", "False").lower() == "true"

    # Limites de entrada e de contexto enviados ao modelo.
    MAX_PROMPT_LENGTH: int = int(os.getenv("MAX_PROMPT_LENGTH", "10000"))
    MAX_CONTEXT_MESSAGES: int = int(os.getenv("MAX_CONTEXT_MESSAGES", "12"))
    MAX_CONTEXT_CHARS: int = int(os.getenv("MAX_CONTEXT_CHARS", "30000"))
    MAX_CONTENT_LENGTH: int = int(os.getenv("MAX_REQUEST_BYTES", "65536"))

    # Janela de contexto do modelo usada para estimar "tokens disponíveis" na
    # interface. É uma aproximação da capacidade do modelo, não uma cota de
    # faturamento — a API do Gemini não expõe a cota restante de uma chave.
    GEMINI_MAX_CONTEXT_TOKENS: int = int(os.getenv("GEMINI_MAX_CONTEXT_TOKENS", "1000000"))

    # Teto diário global (todos os usuários) para proteger a chave da API.
    # 0 desativa. É em memória: zera ao reiniciar e vale por processo.
    DAILY_REQUEST_BUDGET: int = int(os.getenv("DAILY_REQUEST_BUDGET", "0"))
    DAILY_TOKEN_BUDGET: int = int(os.getenv("DAILY_TOKEN_BUDGET", "0"))

    # Quantos proxies confiáveis ficam na frente do app (ex: 1 no Render).
    # Com 0, o rate limit usa o IP da conexão, que atrás de proxy é o do proxy.
    TRUSTED_PROXY_COUNT: int = int(os.getenv("TRUSTED_PROXY_COUNT", "0"))

    # Limite simples por IP. Para múltiplas instâncias, substitua por Redis.
    RATE_LIMIT_REQUESTS: int = int(os.getenv("RATE_LIMIT_REQUESTS", "10"))
    RATE_LIMIT_WINDOW_SECONDS: int = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))

    # Quantidade de registros preservados no localStorage do navegador.
    MAX_HISTORY_ITEMS: int = int(os.getenv("MAX_HISTORY_ITEMS", "50"))


if Config.GEMINI_MODEL not in Config.ALLOWED_GEMINI_MODELS:
    _fallback_model = next(iter(Config.ALLOWED_GEMINI_MODELS))
    logger.warning(
        "GEMINI_MODEL=%s não está em ALLOWED_GEMINI_MODELS; usando %s.",
        Config.GEMINI_MODEL,
        _fallback_model,
    )
    Config.GEMINI_MODEL = _fallback_model
