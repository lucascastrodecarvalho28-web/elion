
from elion.core.providers.base import BaseAIProvider


class MockAIProvider(BaseAIProvider):
    """Provedor simulado para testes do ELION."""

    def generate_response(self, message: str) -> str:
        return f"Resposta simulada: {message}"
