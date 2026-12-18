"""Rotas HTTP stateless do AI Prompt Studio."""

from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
import logging
import math
from pathlib import Path
from threading import Lock
import time
from uuid import uuid4

import bleach
from flask import Flask, jsonify, render_template, request, send_from_directory
import mistune
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from services.gemini_service import CATEGORIES, DEFAULT_CATEGORY, GeminiServiceError, generate_response

logger = logging.getLogger(__name__)
app = Flask(__name__)
app.config.from_object(Config)
if Config.TRUSTED_PROXY_COUNT > 0:
    # Atrás de um proxy (Render), remote_addr seria o IP do proxy e todos os
    # usuários dividiriam o mesmo limite. Confia só no número de saltos informado.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=Config.TRUSTED_PROXY_COUNT)

# As imagens ficam na raiz do repositório (também usadas pelos READMEs).
ASSETS_DIRECTORY = Path(app.root_path).parent / "assets"
MARKDOWN = mistune.create_markdown(escape=True, plugins=["strikethrough", "table"])
ALLOWED_MARKDOWN_TAGS = {
    "a", "blockquote", "br", "code", "del", "em", "h1", "h2", "h3", "h4",
    "h5", "h6", "hr", "li", "ol", "p", "pre", "strong", "table", "tbody",
    "td", "th", "thead", "tr", "ul",
}

_rate_limit_entries: dict[str, deque[float]] = defaultdict(deque)
_rate_limit_lock = Lock()
_RATE_LIMIT_SWEEP_THRESHOLD = 1000

# Contador de tokens consumidos por todos os usuários desde que o processo
# subiu. Em memória (zera ao reiniciar o servidor) e não persiste entre
# múltiplas instâncias/workers — suficiente para dar uma noção de uso
# agregado, não é um mecanismo de cota ou faturamento.
_global_tokens_lock = Lock()
_global_tokens_spent = 0


def _add_global_tokens(amount: int) -> int:
    global _global_tokens_spent
    with _global_tokens_lock:
        _global_tokens_spent += amount
        return _global_tokens_spent


# Teto diário global (opcional) para que uma chave pública não seja drenada.
# Em memória e por processo, como os contadores acima.
_daily_budget_lock = Lock()
_daily_budget = {"day": None, "requests": 0, "tokens": 0}


def _reset_daily_budget_if_needed() -> None:
    # Vira o dia junto com os limites dos modelos e as cotas diárias do Google.
    today = _quota_day()
    if _daily_budget["day"] != today:
        _daily_budget.update(day=today, requests=0, tokens=0)


def _reserve_daily_request() -> bool:
    """Reserva uma solicitação no teto diário; False quando o teto foi atingido."""
    request_budget = int(app.config["DAILY_REQUEST_BUDGET"])
    token_budget = int(app.config["DAILY_TOKEN_BUDGET"])
    with _daily_budget_lock:
        _reset_daily_budget_if_needed()
        if request_budget > 0 and _daily_budget["requests"] >= request_budget:
            return False
        if token_budget > 0 and _daily_budget["tokens"] >= token_budget:
            return False
        _daily_budget["requests"] += 1
        return True


def _record_tokens(amount: int | None, model: str | None = None) -> int | None:
    """Soma tokens cobrados ao contador global, ao teto diário e ao modelo usado."""
    if amount is None:
        return None
    with _daily_budget_lock:
        _reset_daily_budget_if_needed()
        _daily_budget["tokens"] += amount
    if model in _model_stats:
        with _model_stats_lock:
            stats = _model_stats[model]
            _reset_model_day_if_needed(stats)
            stats["tokens_used"] += amount
    return _add_global_tokens(amount)


# Uso de cada modelo no dia, somando todos os usuários: solicitações, tokens e,
# quando a própria API já avisou (erro 429), qual é a cota real excedida. Em
# memória e por processo, como os contadores acima. O dia vira à meia-noite do
# Pacífico, quando o Google zera as cotas diárias (RPD).
try:
    from zoneinfo import ZoneInfo

    _QUOTA_TIMEZONE = ZoneInfo("America/Los_Angeles")
except Exception:  # sem base de fusos no sistema: aproxima pelo horário padrão
    _QUOTA_TIMEZONE = timezone(timedelta(hours=-8))

_model_stats_lock = Lock()
_model_stats: dict[str, dict] = {
    model_id: {
        "day": None,
        "requests_used": 0,
        "tokens_used": 0,
        "quota_id": None,
        "quota_limit": None,
        "limit_reached": False,
    }
    for model_id in Config.ALLOWED_GEMINI_MODELS
}


def _quota_day() -> date:
    return datetime.now(_QUOTA_TIMEZONE).date()


def _next_quota_reset() -> datetime:
    """Próxima meia-noite do Pacífico (quando os limites diários zeram), em UTC."""
    next_day = _quota_day() + timedelta(days=1)
    midnight = datetime(next_day.year, next_day.month, next_day.day, tzinfo=_QUOTA_TIMEZONE)
    return midnight.astimezone(timezone.utc)


def _quota_retry_at(quota_id: str | None) -> datetime | None:
    """Quando a cota informada pelo Google (erro 429) deve liberar de novo."""
    quota = (quota_id or "").lower()
    if "minute" in quota:
        return datetime.now(timezone.utc) + timedelta(seconds=60)
    if "day" in quota:
        return _next_quota_reset()
    return None


def _reset_model_day_if_needed(stats: dict) -> None:
    today = _quota_day()
    if stats["day"] != today:
        stats.update(day=today, requests_used=0, tokens_used=0, limit_reached=False)


def _model_daily_limits(model: str) -> dict[str, int]:
    limits = app.config["MODEL_DAILY_LIMITS"].get(model, {})
    return {"requests": int(limits.get("requests", 0)), "tokens": int(limits.get("tokens", 0))}


def _model_daily_limit_reached(stats: dict, limits: dict[str, int]) -> bool:
    return (
        (limits["requests"] > 0 and stats["requests_used"] >= limits["requests"])
        or (limits["tokens"] > 0 and stats["tokens_used"] >= limits["tokens"])
    )


def _reserve_model_request(model: str) -> bool:
    """Reserva uma solicitação no limite diário do modelo; False quando ele foi atingido."""
    limits = _model_daily_limits(model)
    with _model_stats_lock:
        stats = _model_stats[model]
        _reset_model_day_if_needed(stats)
        if _model_daily_limit_reached(stats, limits):
            return False
        stats["requests_used"] += 1
        return True


def _record_model_success(model: str) -> None:
    with _model_stats_lock:
        _model_stats[model]["limit_reached"] = False


def _record_model_quota_hit(model: str, quota_id: str | None, quota_limit: int | None) -> None:
    if quota_limit is None:
        return
    with _model_stats_lock:
        stats = _model_stats[model]
        stats["quota_id"] = quota_id
        stats["quota_limit"] = quota_limit
        stats["limit_reached"] = True


def _model_usage_entry(model_id: str, label: str) -> dict:
    """Uso do modelo no dia. Chame com _model_stats_lock adquirido."""
    stats = _model_stats[model_id]
    _reset_model_day_if_needed(stats)
    limits = _model_daily_limits(model_id)
    return {
        "id": model_id,
        "label": label,
        "requests_used": stats["requests_used"],
        "tokens_used": stats["tokens_used"],
        "daily_request_limit": limits["requests"],
        "daily_token_limit": limits["tokens"],
        "daily_limit_reached": _model_daily_limit_reached(stats, limits),
        "quota_id": stats["quota_id"],
        "quota_limit": stats["quota_limit"],
        "limit_reached": stats["limit_reached"],
        "resets_at": _iso_utc(_next_quota_reset()),
    }


def _model_usage_snapshot() -> list[dict]:
    with _model_stats_lock:
        return [
            _model_usage_entry(model_id, label)
            for model_id, label in Config.ALLOWED_GEMINI_MODELS.items()
        ]


def _model_usage_for(model: str) -> dict:
    with _model_stats_lock:
        return _model_usage_entry(model, Config.ALLOWED_GEMINI_MODELS[model])


def _iso_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _error(message: str, code: str, status: int, *, retry_at: datetime | None = None, **headers):
    body = {"error": message, "code": code}
    if retry_at is not None:
        # Informa quando o limite libera; o navegador mostra no fuso de quem usa.
        body["retry_at"] = _iso_utc(retry_at)
        headers.setdefault(
            "Retry_After",
            max(1, math.ceil((retry_at - datetime.now(timezone.utc)).total_seconds())),
        )
    response = jsonify(body)
    for name, value in headers.items():
        response.headers[name.replace("_", "-")] = str(value)
    return response, status


def _validate_language(value, *, field_name: str, default: str | None = None):
    """Valida nomes curtos de idioma antes de inseri-los na instrução do modelo."""
    if value is None and default is not None:
        value = default
    if not isinstance(value, str) or not value.strip():
        label = "original" if field_name == "source_language" else "de destino"
        return None, _error(
            f"Escolha o idioma {label} da tradução.",
            f"missing_{field_name}",
            400,
        )

    language = " ".join(value.strip().split())
    is_valid_name = (
        2 <= len(language) <= 40
        and all(character.isalpha() or character in {" ", "-"} for character in language)
    )
    if not is_valid_name:
        return None, _error("Escolha um idioma válido.", f"invalid_{field_name}", 400)
    return language, None


def _render_markdown(text: str) -> str:
    """Converte Markdown e remove tags, atributos e protocolos perigosos."""
    rendered = MARKDOWN(text)
    return bleach.clean(
        rendered,
        tags=ALLOWED_MARKDOWN_TAGS,
        attributes={"a": ["href", "title"], "code": ["class"]},
        protocols={"http", "https", "mailto"},
        strip=True,
    )


def _check_rate_limit() -> int | None:
    """Registra a tentativa e retorna Retry-After quando o IP excedeu o limite."""
    limit = max(1, int(app.config["RATE_LIMIT_REQUESTS"]))
    window = max(1, int(app.config["RATE_LIMIT_WINDOW_SECONDS"]))
    client_key = request.remote_addr or "unknown"
    now = time.monotonic()

    with _rate_limit_lock:
        if len(_rate_limit_entries) > _RATE_LIMIT_SWEEP_THRESHOLD:
            # Remove IPs sem tentativas dentro da janela para a memória não crescer sem fim.
            for key in [k for k, v in _rate_limit_entries.items() if not v or v[-1] <= now - window]:
                del _rate_limit_entries[key]
        entries = _rate_limit_entries[client_key]
        while entries and entries[0] <= now - window:
            entries.popleft()
        if len(entries) >= limit:
            return max(1, math.ceil(window - (now - entries[0])))
        entries.append(now)
    return None


def _validate_context(raw_context) -> tuple[list[dict[str, str]] | None, tuple | None]:
    if raw_context in (None, []):
        return [], None
    if not isinstance(raw_context, list):
        return None, _error("O contexto da conversa é inválido.", "invalid_context", 400)

    max_messages = max(0, int(app.config["MAX_CONTEXT_MESSAGES"]))
    if len(raw_context) > max_messages:
        return None, _error(
            f"O contexto pode conter no máximo {max_messages} mensagens.",
            "context_too_large",
            400,
        )

    context: list[dict[str, str]] = []
    total_chars = 0
    expected_role = "user"
    for message in raw_context:
        if not isinstance(message, dict):
            return None, _error("Uma mensagem do contexto é inválida.", "invalid_context", 400)
        role = message.get("role")
        text = message.get("text")
        if role != expected_role or not isinstance(text, str) or not text.strip():
            return None, _error(
                "O contexto deve alternar mensagens válidas entre usuário e IA.",
                "invalid_context_sequence",
                400,
            )
        clean_text = text.strip()
        total_chars += len(clean_text)
        context.append({"role": role, "text": clean_text})
        expected_role = "model" if role == "user" else "user"

    if context and context[-1]["role"] != "model":
        return None, _error(
            "O contexto deve terminar com uma resposta da IA.",
            "invalid_context_sequence",
            400,
        )
    if total_chars > int(app.config["MAX_CONTEXT_CHARS"]):
        return None, _error("O contexto da conversa ficou muito grande. Inicie uma nova conversa.", "context_too_large", 400)
    return context, None


@app.get("/")
def index():
    return render_template(
        "index.html",
        categories=CATEGORIES,
        default_category=DEFAULT_CATEGORY,
        models=Config.ALLOWED_GEMINI_MODELS,
        default_model=Config.GEMINI_MODEL,
        max_prompt_length=app.config["MAX_PROMPT_LENGTH"],
        max_history_items=app.config["MAX_HISTORY_ITEMS"],
        max_context_messages=app.config["MAX_CONTEXT_MESSAGES"],
        max_context_chars=app.config["MAX_CONTEXT_CHARS"],
    )


@app.get("/assets/<path:filename>")
def assets(filename: str):
    return send_from_directory(ASSETS_DIRECTORY, filename)


@app.post("/api/generate")
def generate():
    retry_after = _check_rate_limit()
    if retry_after is not None:
        return _error(
            "Muitas solicitações em pouco tempo.",
            "rate_limit_exceeded",
            429,
            Retry_After=retry_after,
            retry_at=datetime.now(timezone.utc) + timedelta(seconds=retry_after),
        )

    if not request.is_json:
        return _error("Envie os dados no formato JSON.", "invalid_content_type", 415)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error("O corpo da solicitação é inválido.", "invalid_json", 400)

    prompt_value = data.get("prompt")
    if not isinstance(prompt_value, str) or not prompt_value.strip():
        return _error("Digite uma pergunta antes de enviar.", "empty_prompt", 400)
    prompt = prompt_value.strip()
    max_prompt_length = int(app.config["MAX_PROMPT_LENGTH"])
    if len(prompt) > max_prompt_length:
        return _error(
            f"A pergunta ultrapassa o limite de {max_prompt_length} caracteres.",
            "prompt_too_long",
            400,
        )

    category = data.get("category", DEFAULT_CATEGORY)
    if category not in CATEGORIES:
        return _error("Escolha uma categoria válida.", "invalid_category", 400)

    mode = data.get("mode", "task")
    if mode not in {"task", "conversation"}:
        return _error("Escolha um modo de uso válido.", "invalid_mode", 400)

    model = data.get("model", Config.GEMINI_MODEL)
    if model not in Config.ALLOWED_GEMINI_MODELS:
        return _error("Escolha um modelo de IA válido.", "invalid_model", 400)

    context: list[dict[str, str]] = []
    if mode == "conversation":
        context, context_error = _validate_context(data.get("context"))
        if context_error:
            return context_error

    source_language = None
    target_language = None
    if category == "traduzir":
        source_language, language_error = _validate_language(
            data.get("source_language"),
            field_name="source_language",
            default="Detectar automaticamente",
        )
        if language_error:
            return language_error
        target_language, language_error = _validate_language(
            data.get("target_language"),
            field_name="target_language",
        )
        if language_error:
            return language_error

    if not _reserve_daily_request():
        return _error(
            "O limite diário de uso do serviço de IA foi atingido.",
            "daily_budget_exceeded",
            503,
            retry_at=_next_quota_reset(),
        )

    if not _reserve_model_request(model):
        return _error(
            f"O limite diário do {Config.ALLOWED_GEMINI_MODELS[model]} foi atingido. "
            "Enquanto isso, você pode usar o outro modelo.",
            "model_daily_limit_reached",
            503,
            retry_at=_next_quota_reset(),
        )

    try:
        result = generate_response(
            prompt=prompt,
            category=category,
            context=context,
            source_language=source_language,
            target_language=target_language,
            model=model,
        )
    except GeminiServiceError as exc:
        if exc.code == "ai_quota_exceeded":
            _record_model_quota_hit(model, exc.quota_id, exc.quota_limit)
        # Tokens cobrados sem resposta utilizável também entram na conta.
        _record_tokens(exc.total_tokens, model)
        retry_at = _quota_retry_at(exc.quota_id) if exc.code == "ai_quota_exceeded" else None
        return _error(exc.public_message, exc.code, exc.status_code, retry_at=retry_at)
    except Exception:
        logger.exception("Erro inesperado ao gerar resposta")
        return _error("Ocorreu um erro inesperado. Tente novamente.", "internal_error", 500)

    _record_model_success(model)

    # Espaço restante na janela de entrada do modelo, a partir do tamanho real
    # do que foi enviado (instruções + contexto + pergunta). Não é cota.
    tokens_available = (
        max(int(app.config["GEMINI_MAX_CONTEXT_TOKENS"]) - result.prompt_tokens, 0)
        if result.prompt_tokens is not None else None
    )
    global_tokens_spent = _record_tokens(result.total_tokens, model)

    return jsonify({
        "id": str(uuid4()),
        "category": category,
        "category_label": CATEGORIES[category]["label"],
        "mode": mode,
        "source_language": source_language,
        "target_language": target_language,
        "prompt": prompt,
        "answer": result.answer,
        "answer_html": _render_markdown(result.answer),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tokens_spent": result.total_tokens,
        "tokens_prompt": result.prompt_tokens,
        "tokens_completion": result.completion_tokens,
        "tokens_thinking": result.thinking_tokens,
        "truncated": result.truncated,
        "tokens_available": tokens_available,
        "global_tokens_spent": global_tokens_spent,
        "model": model,
        "model_label": Config.ALLOWED_GEMINI_MODELS[model],
        "model_usage": _model_usage_for(model),
    }), 200


@app.get("/api/token-usage")
def token_usage():
    with _global_tokens_lock:
        return jsonify({"global_tokens_spent": _global_tokens_spent}), 200


@app.get("/api/model-usage")
def model_usage():
    return jsonify({"models": _model_usage_snapshot()}), 200


@app.errorhandler(413)
def request_too_large(_error_details):
    return _error("A solicitação é grande demais para ser processada.", "request_too_large", 413)


if __name__ == "__main__":
    app.run(debug=Config.DEBUG, host="0.0.0.0", port=5000)
