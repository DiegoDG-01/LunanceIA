"""Redacta el brief con un modelo de pydantic-ai y su búsqueda web propia.

Solo proveedores con búsqueda del lado de su servidor: el modelo busca y lee las noticias
desde su propia infraestructura; Lunance nunca busca por su cuenta. Un proveedor sin
búsqueda (Ollama) termina la corrida en CONFIG_ERROR con el motivo.

- Gemini, Anthropic y OpenAI Responses: herramientas nativas de pydantic-ai. Leer páginas
  es opcional (OpenAI no tiene lector y se arregla con lo que trae la búsqueda).
- DeepSeek: pydantic-ai no conoce sus herramientas `deepseek_web_search` y
  `deepseek_read_url`, así que se declaran en el cuerpo de la petición. Solo funcionan con
  `deepseek-flash` (con otro modelo DeepSeek responde 400 y lo dice).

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
from pydantic_ai.native_tools import WebFetchTool
from pydantic_ai.settings import ModelSettings
from pydantic_ai.usage import RunUsage, UsageLimits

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
    AIProvider,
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
# Proveedores cuya API trae búsqueda web propia (pydantic-ai la usa como herramienta nativa).
NATIVE_SEARCH_PROVIDERS = frozenset(
    {AIProvider.GOOGLE, AIProvider.ANTHROPIC, AIProvider.OPENAI, AIProvider.DEEPSEEK}
)
DEEPSEEK_SERVER_TOOLS = [
    {"type": "deepseek_web_search"},
    {"type": "deepseek_read_url"},
]
MAX_ERROR_DETAIL = 300


def brief_model_config() -> AIModelConfig:
    """Cada `BRIEF_AI_*` vacío toma el valor de `AI_*`: con el mismo proveedor basta con
    `BRIEF_AI_MODEL_ID` (p. ej. deepseek-v4-pro para gastos y deepseek-flash para briefs).
    La key y la URL solo se heredan si el proveedor es el mismo."""
    base = default_model_config()
    provider = settings.BRIEF_AI_PROVIDER or base.provider
    same_provider = provider == base.provider
    return AIModelConfig(
        provider=provider,
        model_id=settings.BRIEF_AI_MODEL_ID or base.model_id,
        api_key=settings.BRIEF_AI_API_KEY.get_secret_value()
        or (base.api_key if same_provider else ""),
        base_url=settings.BRIEF_AI_BASE_URL or (base.base_url if same_provider else ""),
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
        detail = str(error.body or error)[:MAX_ERROR_DETAIL]
        if error.status_code in (401, 403, 404):
            return BriefWriterConfigError(
                f"El proveedor rechazó la configuración ({error.status_code}): {detail}"
            )
        retryable = error.status_code == 429 or error.status_code >= 500
        return BriefWriterError(
            f"El proveedor respondió {error.status_code}: {detail}", retryable=retryable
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
    def __init__(self, model: Model, model_name: str, provider: str = "") -> None:
        self._model_name = model_name
        if provider == AIProvider.DEEPSEEK:
            capabilities = []
            # pydantic-ai pide el JSON con `response_format: json_object`, que DeepSeek
            # rechaza junto con sus herramientas de búsqueda: se fuerza a texto y el JSON
            # se valida igual al leer la respuesta (`PromptedOutput`).
            model_settings: ModelSettings = {
                "extra_body": {
                    "tools": DEEPSEEK_SERVER_TOOLS,
                    "response_format": {"type": "text"},
                }
            }
        else:
            # Sin `local`: si el modelo no busca por sí mismo, la corrida falla en vez de
            # buscar desde este servidor.
            capabilities = [
                WebSearch(local=False),
                WebFetch(native=WebFetchTool(optional=True), local=False),
            ]
            model_settings = {}
        self._agent: Agent[None, BriefDraft] = Agent(
            model,
            output_type=PromptedOutput(BriefDraft),
            instructions=SYSTEM_PROMPT,
            capabilities=capabilities,
            model_settings=model_settings,
            retries=OUTPUT_RETRIES,
        )

    @property
    def model_name(self) -> str:
        return self._model_name

    async def write(self, request: BriefRequest) -> BriefWriterResult:
        # Se pasa desde fuera para conservar los tokens aunque la corrida falle.
        usage = RunUsage()
        try:
            result = await self._agent.run(
                user_prompt(request),
                usage=usage,
                usage_limits=UsageLimits(request_limit=MAX_REQUESTS_PER_BRIEF),
            )
        except Exception as error:
            translated = _translate(error)
            translated.usage = _usage(usage)
            raise translated from error
        return BriefWriterResult(
            draft=result.output, usage=_usage(usage), model_name=self._model_name
        )


def _usage(usage: RunUsage) -> BriefWriterUsage:
    return BriefWriterUsage(
        input_tokens=usage.input_tokens or 0,
        output_tokens=usage.output_tokens or 0,
        requests=usage.requests or 0,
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
    if config.provider not in NATIVE_SEARCH_PROVIDERS:
        allowed = ", ".join(sorted(NATIVE_SEARCH_PROVIDERS))
        return UnconfiguredBriefWriter(
            f"El proveedor '{config.provider}' no tiene búsqueda web propia. Para generar "
            f"briefs configura BRIEF_AI_PROVIDER con uno de: {allowed} (AI_PROVIDER puede "
            "seguir con el que usas para lo demás)."
        )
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
    return PydanticAIBriefWriter(
        model, f"{config.provider}:{config.model_id}", provider=config.provider
    )
