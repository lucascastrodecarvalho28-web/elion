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

    def generate_conversation(
        self,
        messages: list[dict[str, str]],
    ) -> str:
        """Compatibilidade para provedores sem suporte a histórico."""
        if not isinstance(messages, list) or not messages:
            raise ValueError("O histórico não pode estar vazio.")

        for message in messages:
            if (
                not isinstance(message, dict)
                or message.get("role") not in {"user", "assistant"}
                or not isinstance(message.get("content"), str)
            ):
                raise ValueError("O histórico contém uma mensagem inválida.")

        user_messages = [
            message["content"]
            for message in messages
            if message["role"] == "user"
        ]

        if not user_messages:
            raise ValueError("O histórico precisa conter uma mensagem do usuário.")

        # Provedores legados recebem apenas a última mensagem.
        # O histórico completo não é preservado nesse fallback.
        return self.generate_response(user_messages[-1])
