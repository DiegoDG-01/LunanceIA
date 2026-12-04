"""Redacta el brief con un modelo de pydantic-ai y búsqueda web.

La búsqueda funciona con cualquier modelo que sepa usar herramientas: si el modelo tiene
búsqueda propia (Gemini, OpenAI Responses, Anthropic) se usa esa; si no (Ollama, DeepSeek),
pydantic-ai la reemplaza con DuckDuckGo y un lector de páginas local.

La salida se pide como JSON en texto (`PromptedOutput`) y no como llamada a herramienta:
así sirve también con modelos que no permiten combinar su búsqueda propia con
herramientas de salida en la misma petición.
"""

import logging
import os

from pydantic_ai import Agent, PromptedOutput
from pydantic_ai.capabilities import WebFetch, WebSearch
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelAuthenticationError,
    ModelConnectionError,
    ModelHTTPError,
    ModelNotFoundError,
    ModelQuotaExceededError,
    ModelRateLimitError,
    ModelRequestTimeout,
    ModelServerError,
    ModelUnavailableError,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
    UserError,
)
from pydantic_ai.models import Model
from pydantic_ai.usage import UsageLimits

from application.briefs.generation.draft import BriefDraft
from application.briefs.generation.prompt import SYSTEM_PROMPT, user_prompt
from application.interfaces.brief_writer import (
    BriefRequest,
    BriefWriterConfigError,
    BriefWriterError,
    BriefWriterResult,
    BriefWriterUsage,
)
from infrastructure.config.settings import settings
from infrastructure.external_services.agents.model_factory import (
    AIModelConfig,
    build_model,
    default_model_config,
)

logger = logging.getLogger(__name__)

# pydantic-ai imprime un banner en la primera corrida; en un servidor solo ensucia el log.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

# Tope de peticiones al modelo por brief (búsquedas, lecturas y reintentos incluidos):
# corta un ciclo que se alargue y con eso el costo.
MAX_REQUESTS_PER_BRIEF = 60
OUTPUT_RETRIES = 2


def brief_model_config() -> AIModelConfig:
    """`BRIEF_AI_*` si está configurado; si no, el modelo global (`AI_*`)."""
    if not settings.BRIEF_AI_PROVIDER:
        return default_model_config()
    return AIModelConfig(
        provider=settings.BRIEF_AI_PROVIDER,
        model_id=settings.BRIEF_AI_MODEL_ID or settings.AI_MODEL_ID,
        api_key=settings.BRIEF_AI_API_KEY.get_secret_value(),
        base_url=settings.BRIEF_AI_BASE_URL,
    )


def _translate(error: Exception) -> BriefWriterError:
    """Lleva los errores del proveedor a lo que la generación entiende: configuración
    (no se reintenta), pasajero (se reintenta una vez) o definitivo."""
    if isinstance(error, (ModelAuthenticationError, ModelNotFoundError, UserError)):
        return BriefWriterConfigError(f"La configuración del modelo no sirve: {error}")
    if isinstance(error, ModelQuotaExceededError):
        return BriefWriterError(f"Se agotó la cuota del proveedor: {error}")
    if isinstance(
        error,
        (
            ModelRateLimitError,
            ModelUnavailableError,
            ModelServerError,
            ModelConnectionError,
            ModelRequestTimeout,
        ),
    ):
        return BriefWriterError(
            f"Error pasajero del proveedor: {error}", retryable=True
        )
    if isinstance(error, ModelHTTPError):
        if error.status_code in (401, 403, 404):
            return BriefWriterConfigError(
                f"El proveedor rechazó la configuración ({error.status_code})"
            )
        retryable = error.status_code == 429 or error.status_code >= 500
        return BriefWriterError(
            f"El proveedor respondió {error.status_code}", retryable=retryable
        )
    if isinstance(error, UsageLimitExceeded):
        return BriefWriterError(
            f"El modelo superó el tope de {MAX_REQUESTS_PER_BRIEF} peticiones"
        )
    if isinstance(error, UnexpectedModelBehavior):
        return BriefWriterError(f"El modelo no devolvió un brief válido: {error}")
    if isinstance(error, ModelAPIError):
        return BriefWriterError(f"Error del proveedor: {error}", retryable=True)
    return BriefWriterError(f"Error al redactar el brief: {type(error).__name__}")


class PydanticAIBriefWriter:
    def __init__(self, model: Model, model_name: str) -> None:
        self._model_name = model_name
        self._agent: Agent[None, BriefDraft] = Agent(
            model,
            output_type=PromptedOutput(BriefDraft),
            instructions=SYSTEM_PROMPT,
            capabilities=[WebSearch(local=True), WebFetch(local=True)],
            retries=OUTPUT_RETRIES,
        )

    @property
    def model_name(self) -> str:
        return self._model_name

    async def write(self, request: BriefRequest) -> BriefWriterResult:
        try:
            result = await self._agent.run(
                user_prompt(request),
                usage_limits=UsageLimits(request_limit=MAX_REQUESTS_PER_BRIEF),
            )
        except Exception as error:
            raise _translate(error) from error
        usage = result.usage
        return BriefWriterResult(
            draft=result.output,
            usage=BriefWriterUsage(
                input_tokens=usage.input_tokens or 0,
                output_tokens=usage.output_tokens or 0,
                requests=usage.requests or 0,
            ),
            model_name=self._model_name,
        )


class UnconfiguredBriefWriter:
    """Para cuando el modelo no se puede construir (p. ej. `AI_PROVIDER=test`)."""

    def __init__(self, reason: str) -> None:
        self._reason = reason

    @property
    def model_name(self) -> str:
        return "sin configurar"

    async def write(self, request: BriefRequest) -> BriefWriterResult:
        raise BriefWriterConfigError(self._reason)


def build_brief_writer() -> PydanticAIBriefWriter | UnconfiguredBriefWriter:
    config = brief_model_config()
    try:
        model = build_model(config)
    # Cada proveedor falla distinto al construirse (key faltante, cliente ausente): lo
    # que sea, la corrida termina en CONFIG_ERROR con el motivo en vez de tumbar el job.
    except Exception as error:  # noqa: BLE001
        return UnconfiguredBriefWriter(f"No se pudo crear el modelo: {error}")
    if model is None:
        return UnconfiguredBriefWriter(
            f"El proveedor '{config.provider}' no genera briefs"
        )
    return PydanticAIBriefWriter(model, f"{config.provider}:{config.model_id}")
