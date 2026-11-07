
from elion.core.providers.base import BaseAIProvider
from elion.core.providers.capabilities import ProviderCapabilities


class MockAIProvider(BaseAIProvider):
    provider_name = "mock"
    model_name = "mock-model"
    """Provedor simulado para testes do ELION."""

    @property
    def capabilities(self) -> ProviderCapabilities:
        """Capacidades oferecidas pelo provider simulado."""
        return ProviderCapabilities(
            streaming=False,
            tools=False,
            vision=False,
            audio_input=False,
            audio_output=False,
            structured_output=False,
        )

    def generate_response(self, message: str) -> str:
        return f"Resposta simulada: {message}"
