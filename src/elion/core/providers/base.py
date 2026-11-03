
from abc import ABC, abstractmethod


class BaseAIProvider(ABC):
    """Interface padrão para provedores de inteligência artificial."""

    @abstractmethod
    def generate_response(self, message: str) -> str:
        """Recebe uma mensagem e retorna uma resposta."""
        pass
