
from elion.core.providers.base import BaseAIProvider
from elion.core.providers.mock import MockAIProvider
from elion.core.providers.deepseek import DeepSeekAIProvider

def create_provider(name: str) -> BaseAIProvider:
    """Cria um provedor de IA pelo nome."""

    if not isinstance(name, str):
        raise TypeError("O nome do provedor precisa ser um texto.")

    providers = {
    "mock": MockAIProvider,
    "deepseek": DeepSeekAIProvider,
}
    

    provider_class = providers.get(name.strip().lower())

    if provider_class is None:
        raise ValueError(f"Provedor não encontrado: {name}")

    return provider_class()
