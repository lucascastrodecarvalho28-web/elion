import math
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass

from elion.core.providers.capabilities import ProviderCapabilities
from elion.core.usage.models import TokenUsage


DEFAULT_PROVIDER_TIMEOUT_SECONDS = 30.0
PROVIDER_TIMEOUT_ENV = "ELION_PROVIDER_TIMEOUT_SECONDS"


def resolve_provider_timeout(value: float | None = None) -> float:
    """Valida o prazo total do provedor, vindo do ambiente ou explícito."""
    if value is None:
        raw = os.getenv(PROVIDER_TIMEOUT_ENV)
        if raw is None or not raw.strip():
            return DEFAULT_PROVIDER_TIMEOUT_SECONDS

        try:
            timeout = float(raw.strip())
        except ValueError:
            raise ValueError(
                f"{PROVIDER_TIMEOUT_ENV} precisa ser um número."
            ) from None

        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError(
                f"{PROVIDER_TIMEOUT_ENV} precisa ser maior que zero e finito."
            )
        return timeout

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError(
            "provider_timeout_seconds precisa ser um número maior que zero e finito."
        )
    return float(value)


@dataclass(frozen=True)
class ProviderResult:
    response: str
    usage: TokenUsage | None = None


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

    def generate_conversation_result(
        self,
        messages: list[dict[str, str]],
    ) -> ProviderResult:
        """Retorna o resultado e o uso da mesma tentativa.

        Uma exceção pode informar o uso da tentativa em `elion_usage`.
        """
        return ProviderResult(self.generate_conversation(messages))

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
                or not message["content"].strip()
            ):
                raise ValueError("O histórico contém uma mensagem inválida.")

        if messages[-1]["role"] != "user":
            raise ValueError("A última mensagem precisa ser do usuário.")

        # Provedores legados recebem apenas a última mensagem.
        # O histórico completo não é preservado nesse fallback.
        return self.generate_response(messages[-1]["content"])
