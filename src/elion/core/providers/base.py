from abc import ABC, abstractmethod

from elion.core.providers.capabilities import ProviderCapabilities


class BaseAIProvider(ABC):
    """Interface padrão para provedores de inteligência artificial."""

    provider_name: str = "unknown"
    model_name: str = "unknown"

    @property
    def provider_id(self) -> str:
        """Identificação única do provedor e do modelo."""
        return f"{self.provider_name}:{self.model_name}"

    @property
    def capabilities(self) -> ProviderCapabilities:
        """Retorna as capacidades conhecidas do provider."""
        return ProviderCapabilities()

    @abstractmethod
    def generate_response(self, message: str) -> str:
        """Recebe uma mensagem e retorna uma resposta."""
        pass
