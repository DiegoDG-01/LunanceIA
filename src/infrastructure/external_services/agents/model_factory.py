"""Construye el modelo de IA a partir de una configuración.

`build_model()` sin argumentos usa la configuración global (`AI_*`). Quien necesite otro
modelo (los briefs, o en el futuro la key de un usuario) le pasa su propia
`AIModelConfig`: el factory no lee `settings` por su cuenta.
"""

from dataclasses import dataclass
from enum import StrEnum

from pydantic_ai.models import Model

from infrastructure.config.settings import settings
from shared.exceptions.domain import InvalidAIProviderError

# Ollama local por defecto si no se da `base_url`.
OLLAMA_DEFAULT_BASE_URL = "http://localhost:11434/v1"
MOONSHOT_BASE_URL = "https://api.moonshot.ai/v1"


class AIProvider(StrEnum):
    OLLAMA = "ollama"
    GOOGLE = "google-gla"
    DEEPSEEK = "deepseek"
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    MOONSHOT = "moonshot"
    TEST = "test"


@dataclass(frozen=True, slots=True)
class AIModelConfig:
    provider: str
    model_id: str
    api_key: str = ""
    base_url: str = ""


def default_model_config() -> AIModelConfig:
    return AIModelConfig(
        provider=settings.AI_PROVIDER,
        model_id=settings.AI_MODEL_ID,
        api_key=settings.AI_API_KEY,
        base_url=settings.AI_BASE_URL,
    )


def build_model(config: AIModelConfig | None = None) -> Model | None:
    """El modelo de la configuración dada (la global si no se pasa). None con `test`."""
    config = config or default_model_config()
    api_key = config.api_key or None
    base_url = config.base_url or None
    match config.provider:
        case AIProvider.OLLAMA:
            from pydantic_ai.models.openai import OpenAIChatModel
            from pydantic_ai.providers.ollama import OllamaProvider

            return OpenAIChatModel(
                model_name=config.model_id,
                provider=OllamaProvider(
                    base_url=base_url or OLLAMA_DEFAULT_BASE_URL, api_key=api_key
                ),
            )
        case AIProvider.GOOGLE:
            from pydantic_ai.models.google import GoogleModel
            from pydantic_ai.providers.google import GoogleProvider

            return GoogleModel(
                model_name=config.model_id,
                provider=GoogleProvider(api_key=api_key),
            )
        case AIProvider.DEEPSEEK:
            from pydantic_ai.models.openai import OpenAIChatModel
            from pydantic_ai.providers.deepseek import DeepSeekProvider

            return OpenAIChatModel(
                model_name=config.model_id,
                provider=DeepSeekProvider(api_key=api_key),
            )
        case AIProvider.ANTHROPIC:
            from pydantic_ai.models.anthropic import AnthropicModel
            from pydantic_ai.providers.anthropic import AnthropicProvider

            return AnthropicModel(
                model_name=config.model_id,
                provider=AnthropicProvider(api_key=api_key, base_url=base_url),
            )
        case AIProvider.OPENAI:
            # Responses (no Chat Completions): es la API de OpenAI con búsqueda web propia.
            from pydantic_ai.models.openai import OpenAIResponsesModel
            from pydantic_ai.providers.openai import OpenAIProvider

            return OpenAIResponsesModel(
                model_name=config.model_id,
                provider=OpenAIProvider(api_key=api_key, base_url=base_url),
            )
        case AIProvider.MOONSHOT:
            # Kimi por su API Responses (compatible con la de OpenAI): ahí está su búsqueda
            # web del lado del servidor; en Chat Completions no la tiene.
            from pydantic_ai.models.openai import OpenAIResponsesModel
            from pydantic_ai.providers.openai import OpenAIProvider

            return OpenAIResponsesModel(
                model_name=config.model_id,
                provider=OpenAIProvider(
                    api_key=api_key, base_url=base_url or MOONSHOT_BASE_URL
                ),
                # Kimi rechaza `text.format: json_object`, que pydantic-ai usaría para
                # pedir JSON en texto; sin él lo pide en las instrucciones y lo valida igual.
                profile={"supports_json_object_output": False},
            )
        case AIProvider.TEST:
            return None
        case _:
            raise InvalidAIProviderError(provider=str(config.provider))
