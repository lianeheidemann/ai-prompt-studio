"""Integração stateless com a API do Google Gemini."""

from dataclasses import dataclass
from functools import lru_cache
import logging
import re

from google import genai
from google.genai import errors, types

from config import Config

logger = logging.getLogger(__name__)

CATEGORIES = {
    "resumir": {
        "label": "Resumir texto",
        "icon": "summarize",
        "temperature": 0.3,
        "max_output_tokens": 3072,
        "thinking": "low",
        "placeholder": "Cole ou digite o texto que você quer resumir.",
        "button_label": "Resumir",
        "instruction": (
            "Você é um assistente especializado em resumir textos. Reduza o texto "
            "original para no máximo 50% do seu tamanho, usando poucas frases ou "
            "tópicos curtos. Mantenha apenas as ideias centrais e descarte exemplos, "
            "repetições e detalhes secundários — não reescreva o texto quase por "
            "inteiro apenas reorganizando em tópicos."
        ),
    },
    "traduzir": {
        "label": "Traduzir",
        "icon": "translate",
        "temperature": 0.2,
        "max_output_tokens": 4096,
        "thinking": "low",
        "placeholder": "Digite o texto que você quer traduzir.",
        "button_label": "Traduzir",
        "instruction": (
            "Você é um assistente especializado em tradução. Identifique o idioma "
            "de origem e traduza para o idioma de destino informado. Preserve o "
            "sentido, o tom, a formatação e o contexto original."
        ),
    },
    "analisar": {
        "label": "Analisar",
        "icon": "insights",
        "temperature": 0.4,
        "max_output_tokens": 8192,
        "thinking": "default",
        "placeholder": "Cole o conteúdo que você quer analisar (texto, dados, código ou cenário).",
        "button_label": "Analisar",
        "instruction": (
            "Você é um analista sênior especializado em avaliar conteúdos diversos "
            "(textos, dados, código ou cenários). Identifique os pontos principais, "
            "forças, riscos e sugestões práticas, com linguagem clara e objetiva."
        ),
    },
    "gerar_codigo": {
        "label": "Gerar código",
        "icon": "terminal",
        "temperature": 0.4,
        "max_output_tokens": 12288,
        "thinking": "default",
        "placeholder": "Descreva a funcionalidade ou o código que você precisa.",
        "button_label": "Gerar código",
        "instruction": (
            "Você é um engenheiro de software sênior. Gere código limpo, funcional "
            "e seguro, seguindo boas práticas. Declare suposições importantes e "
            "explique brevemente a solução."
        ),
    },
    "melhorar_texto": {
        "label": "Melhorar texto",
        "icon": "auto_awesome",
        "temperature": 0.6,
        "max_output_tokens": 4096,
        "thinking": "low",
        "placeholder": "Cole o texto que você quer melhorar.",
        "button_label": "Melhorar texto",
        "instruction": (
            "Você é um editor e redator especializado em aprimorar textos. Melhore "
            "a clareza, a fluidez, a gramática e o impacto do texto enviado, "
            "preservando o sentido original e o idioma. Apresente o texto melhorado "
            "e explique brevemente as principais mudanças."
        ),
    },
    "ideias": {
        "label": "Ideias",
        "icon": "lightbulb",
        "temperature": 0.9,
        "max_output_tokens": 3072,
        "thinking": "low",
        "placeholder": "Descreva o tema, objetivo ou problema para o qual você quer sugestões.",
        "button_label": "Gerar ideias",
        "instruction": (
            "Você é um facilitador criativo. Gere ideias variadas e originais, "
            "organizadas em tópicos e agrupadas por abordagem quando fizer sentido."
        ),
    },
}

DEFAULT_CATEGORY = "resumir"
CONVERSATION_INSTRUCTION = (
    "No modo de conversa, considere as mensagens anteriores fornecidas e mantenha "
    "continuidade. Não afirme lembrar de informações que não estejam no contexto."
)
LANGUAGE_MATCH_INSTRUCTION = (
    "Responda sempre no mesmo idioma da mensagem mais recente do usuário, "
    "independentemente do idioma destas instruções, a menos que o usuário peça "
    "explicitamente uma resposta em outro idioma."
)


@dataclass(frozen=True)
class GenerationResult:
    """Resposta da IA com o uso de tokens reportado pela API do Gemini."""

    answer: str
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    thinking_tokens: int | None = None
    truncated: bool = False


class GeminiServiceError(Exception):
    """Falha da integração com uma mensagem segura para o usuário."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "ai_error",
        status_code: int = 502,
        quota_id: str | None = None,
        quota_limit: int | None = None,
        total_tokens: int | None = None,
    ):
        super().__init__(message)
        self.public_message = message
        self.code = code
        self.status_code = status_code
        # Preenchidos apenas quando a própria API do Gemini informa, no corpo
        # do erro 429, qual cota foi excedida e o valor exato dela (ex: 20
        # solicitações/dia). Não é algo que possamos consultar antecipadamente.
        self.quota_id = quota_id
        self.quota_limit = quota_limit
        # Tokens que a API cobrou mesmo sem entregar uma resposta utilizável
        # (ex: resposta bloqueada ou vazia). Permite contabilizar o gasto real.
        self.total_tokens = total_tokens


@lru_cache(maxsize=1)
def _get_client() -> genai.Client:
    if not Config.GEMINI_API_KEY:
        raise GeminiServiceError(
            "O serviço de IA ainda não foi configurado. Contate o administrador.",
            code="ai_not_configured",
            status_code=503,
        )
    # Sem timeout, uma chamada lenta pode ser encerrada pelo gunicorn depois
    # de já ter sido cobrada; o usuário recebe erro e reenvia (paga duas vezes).
    return genai.Client(
        api_key=Config.GEMINI_API_KEY,
        http_options=types.HttpOptions(timeout=Config.GEMINI_TIMEOUT_SECONDS * 1000),
    )


def _to_content(message: dict[str, str]) -> types.Content:
    return types.Content(
        role=message["role"],
        parts=[types.Part.from_text(text=message["text"])],
    )


def build_system_instruction(
    category: str,
    *,
    conversation: bool = False,
    source_language: str | None = None,
    target_language: str | None = None,
) -> str:
    """Monta a instrução de sistema exatamente como ela é enviada ao modelo."""
    system_instruction = CATEGORIES[category]["instruction"]
    if category == "traduzir":
        system_instruction += (
            f"\n\nO idioma de origem é {source_language or 'detectado automaticamente'}. "
            f"O idioma de destino obrigatório é {target_language}. "
            "Entregue somente a tradução, salvo se o usuário pedir explicações."
        )
    else:
        system_instruction = f"{system_instruction}\n\n{LANGUAGE_MATCH_INSTRUCTION}"
    if conversation:
        system_instruction = f"{system_instruction}\n\n{CONVERSATION_INSTRUCTION}"
    return system_instruction


def max_output_tokens_for(category: str) -> int:
    """Limite de saída da categoria, respeitando o teto global configurado."""
    category_limit = int(CATEGORIES[category]["max_output_tokens"])
    global_limit = int(Config.GEMINI_MAX_OUTPUT_TOKENS)
    return min(category_limit, global_limit) if global_limit > 0 else category_limit


def thinking_config_for(category: str, model: str) -> types.ThinkingConfig | None:
    """Reduz o raciocínio (tokens cobrados) em tarefas simples.

    A família Gemini 3 usa ``thinking_level``; modelos anteriores usam
    ``thinking_budget``. Categorias "default" deixam o modelo decidir.
    """
    if not Config.GEMINI_REDUCE_THINKING or CATEGORIES[category].get("thinking") != "low":
        return None
    if model.startswith("gemini-3"):
        return types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)
    return types.ThinkingConfig(thinking_budget=0)


def _quota_from_details(details) -> tuple[str, int] | None:
    """Lê QuotaFailure do corpo estruturado do erro da API."""
    if not isinstance(details, dict):
        return None
    error_body = details.get("error", details)
    for detail in error_body.get("details", []) or []:
        if not isinstance(detail, dict):
            continue
        for violation in detail.get("violations", []) or []:
            quota_id = violation.get("quotaId")
            quota_value = violation.get("quotaValue")
            if quota_id and str(quota_value or "").isdigit():
                return quota_id, int(quota_value)
    return None


_QUOTA_VIOLATION_PATTERN = re.compile(
    r"'quotaId':\s*'([^']+)'.*?'quotaValue':\s*'(\d+)'", re.DOTALL
)


def _parse_quota_violation(raw_details: str) -> tuple[str, int] | None:
    """Fallback: extrai a cota excedida do texto do erro 429."""
    match = _QUOTA_VIOLATION_PATTERN.search(raw_details)
    if not match:
        return None
    quota_id, quota_value = match.groups()
    return quota_id, int(quota_value)


def _quota_error(quota_violation: tuple[str, int] | None) -> GeminiServiceError:
    return GeminiServiceError(
        "O limite temporário do serviço de IA foi atingido. Tente novamente em alguns instantes.",
        code="ai_quota_exceeded",
        status_code=503,
        quota_id=quota_violation[0] if quota_violation else None,
        quota_limit=quota_violation[1] if quota_violation else None,
    )


def _auth_error() -> GeminiServiceError:
    return GeminiServiceError(
        "O serviço de IA está indisponível por um problema de configuração.",
        code="ai_authentication_error",
        status_code=503,
    )


def _unavailable_error() -> GeminiServiceError:
    return GeminiServiceError(
        "O serviço de IA está temporariamente indisponível. Tente novamente.",
        code="ai_temporarily_unavailable",
        status_code=503,
    )


def _classify_api_error(exc: Exception) -> GeminiServiceError:
    if isinstance(exc, errors.APIError):
        status = getattr(exc, "status", "") or ""
        if exc.code == 429 or status == "RESOURCE_EXHAUSTED":
            return _quota_error(
                _quota_from_details(getattr(exc, "details", None))
                or _parse_quota_violation(str(exc))
            )
        if exc.code in (401, 403):
            return _auth_error()
        if exc.code in (500, 502, 503, 504):
            return _unavailable_error()
        return GeminiServiceError(
            "Não foi possível gerar uma resposta agora. Tente novamente.",
            code="ai_request_failed",
            status_code=502,
        )

    raw_details = f"{type(exc).__name__}: {exc}"
    details = raw_details.lower()
    if any(term in details for term in ("resourceexhausted", "resource_exhausted", "quota", "rate limit")):
        return _quota_error(_parse_quota_violation(raw_details))
    if any(term in details for term in ("api key", "permissiondenied", "unauthenticated")):
        return _auth_error()
    if any(term in details for term in ("timeout", "timed out", "unavailable")):
        return _unavailable_error()
    return GeminiServiceError(
        "Não foi possível gerar uma resposta agora. Tente novamente.",
        code="ai_request_failed",
        status_code=502,
    )


def _is_thinking_config_rejected(exc: Exception) -> bool:
    """Erro 400 por o modelo não aceitar a configuração de raciocínio enviada."""
    return (
        isinstance(exc, errors.APIError)
        and exc.code == 400
        and "thinking" in str(exc).lower()
    )


def _finish_reason(response) -> str | None:
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return None
    reason = getattr(candidates[0], "finish_reason", None)
    if reason is None:
        return None
    return getattr(reason, "name", None) or str(reason)


def generate_response(
    prompt: str,
    category: str,
    context: list[dict[str, str]] | None = None,
    target_language: str | None = None,
    source_language: str | None = None,
    model: str = Config.GEMINI_MODEL,
) -> GenerationResult:
    """Gera uma resposta sem persistir prompt, resposta ou contexto no servidor."""
    metadata = CATEGORIES.get(category)
    if metadata is None:
        raise GeminiServiceError("A categoria informada é inválida.", code="invalid_category", status_code=400)
    if model not in Config.ALLOWED_GEMINI_MODELS:
        raise GeminiServiceError("O modelo de IA informado é inválido.", code="invalid_model", status_code=400)
    if category == "traduzir" and not target_language:
        raise GeminiServiceError(
            "Escolha o idioma de destino da tradução.",
            code="missing_target_language",
            status_code=400,
        )

    context = context or []
    system_instruction = build_system_instruction(
        category,
        conversation=bool(context),
        source_language=source_language,
        target_language=target_language,
    )

    contents: str | list[types.Content]
    if context:
        contents = [_to_content(message) for message in context]
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=prompt)]))
    else:
        contents = prompt

    def _config(thinking: types.ThinkingConfig | None) -> types.GenerateContentConfig:
        return types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=metadata["temperature"],
            max_output_tokens=max_output_tokens_for(category),
            thinking_config=thinking,
        )

    thinking = thinking_config_for(category, model)
    client = _get_client()
    try:
        try:
            response = client.models.generate_content(model=model, contents=contents, config=_config(thinking))
        except Exception as exc:
            # Um 400 não é cobrado: se o modelo recusar o formato de raciocínio,
            # repete uma única vez sem ele em vez de falhar para o usuário.
            if thinking is None or not _is_thinking_config_rejected(exc):
                raise
            logger.warning("Modelo %s recusou thinking_config; repetindo sem ele.", model)
            response = client.models.generate_content(model=model, contents=contents, config=_config(None))
    except GeminiServiceError:
        raise
    except Exception as exc:
        logger.exception("Falha ao consultar a API do Gemini")
        raise _classify_api_error(exc) from exc

    usage = getattr(response, "usage_metadata", None)
    prompt_tokens = getattr(usage, "prompt_token_count", None) if usage is not None else None
    completion_tokens = getattr(usage, "candidates_token_count", None) if usage is not None else None
    thinking_tokens = getattr(usage, "thoughts_token_count", None) if usage is not None else None
    total_tokens = getattr(usage, "total_token_count", None) if usage is not None else None
    finish_reason = _finish_reason(response)
    if usage is not None:
        logger.info(
            "Uso de tokens Gemini: modelo=%s categoria=%s modo=%s prompt_tokens=%s resposta_tokens=%s "
            "thinking_tokens=%s total_tokens=%s finish_reason=%s",
            model,
            category,
            "conversation" if context else "task",
            prompt_tokens,
            completion_tokens,
            thinking_tokens,
            total_tokens,
            finish_reason,
        )

    answer = getattr(response, "text", None)
    if not answer or not answer.strip():
        if finish_reason == "MAX_TOKENS":
            message = "A IA atingiu o limite de tamanho da resposta antes de concluir. Peça algo mais específico."
        else:
            message = "A IA não retornou conteúdo. Reformule a pergunta e tente novamente."
        raise GeminiServiceError(
            message,
            code="ai_empty_response",
            status_code=502,
            total_tokens=total_tokens,
        )
    return GenerationResult(
        answer=answer.strip(),
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        thinking_tokens=thinking_tokens,
        truncated=finish_reason == "MAX_TOKENS",
    )
