from elion.core.providers.base import BaseAIProvider
from elion.core.providers.capabilities import ProviderCapabilities


class MockAIProvider(BaseAIProvider):
    """Provedor simulado para testes do ELION."""

    provider_name = "mock"
    model_name = "mock-model"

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

    def generate_conversation(
        self,
        messages: list[dict[str, str]],
    ) -> str:
        return super().generate_conversation(messages)
