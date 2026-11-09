from elion.core.providers.base import BaseAIProvider
from elion.core.providers.mock import MockAIProvider
from elion.core.providers.deepseek import DeepSeekAIProvider
from elion.core.providers.gemini import GeminiAIProvider


_PROVIDERS: dict[str, type[BaseAIProvider]] = {}


def register_provider(
    name: str,
    provider_class: type[BaseAIProvider],
    replace: bool = False,
) -> None:
    """Registra uma implementação de provider."""

    if not isinstance(name, str) or not name.strip():
        raise ValueError("O nome do provider não pode ser vazio.")

    if not isinstance(provider_class, type):
        raise TypeError("O provider precisa ser uma classe.")

    if not issubclass(provider_class, BaseAIProvider):
        raise TypeError("O provider precisa herdar de BaseAIProvider.")

    provider_name = name.strip().lower()

    if provider_name in _PROVIDERS and not replace:
        raise ValueError(f"Provider já registrado: {provider_name}")

    _PROVIDERS[provider_name] = provider_class


def create_provider(name: str) -> BaseAIProvider:
    """Cria um provider pelo nome."""

    if not isinstance(name, str):
        raise TypeError("O nome do provedor precisa ser um texto.")

    provider_name = name.strip().lower()
    provider_class = _PROVIDERS.get(provider_name)

    if provider_class is None:
        raise ValueError(f"Provedor não encontrado: {name}")

    return provider_class()


def list_providers() -> tuple[str, ...]:
    """Lista os providers registrados."""

    return tuple(sorted(_PROVIDERS))


register_provider("mock", MockAIProvider)
register_provider("deepseek", DeepSeekAIProvider)
register_provider("gemini", GeminiAIProvider)
