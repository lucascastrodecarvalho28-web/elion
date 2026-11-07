from elion.core.providers.base import BaseAIProvider
from elion.core.providers.catalog import ProviderCatalog


class ModelRouter:
    """Seleciona providers conforme as capacidades exigidas."""

    def __init__(
        self,
        providers: list[BaseAIProvider],
        catalog: ProviderCatalog,
    ) -> None:
        if not isinstance(providers, list):
            raise TypeError("providers precisa ser uma lista.")

        if not providers:
            raise ValueError("É necessário informar ao menos um provider.")

        if not isinstance(catalog, ProviderCatalog):
            raise TypeError("catalog precisa ser um ProviderCatalog.")

        for provider in providers:
            if not isinstance(provider, BaseAIProvider):
                raise TypeError(
                    "Todos os elementos precisam herdar de BaseAIProvider."
                )

        self._providers = tuple(providers)
        self._catalog = catalog

    def select(
        self,
        required_capabilities: list[str],
    ) -> BaseAIProvider:
        """Seleciona o primeiro provider com todas as capacidades."""

        if not isinstance(required_capabilities, list):
            raise TypeError("required_capabilities precisa ser uma lista.")

        valid_capabilities = {
            "streaming",
            "tools",
            "vision",
            "audio_input",
            "audio_output",
            "structured_output",
        }

        for capability in required_capabilities:
            if capability not in valid_capabilities:
                raise ValueError(
                    f"Capacidade desconhecida: {capability}"
                )

        for provider in self._providers:
            entry = self._catalog.describe(provider)

            if all(
                getattr(entry.capabilities, capability) is True
                for capability in required_capabilities
            ):
                return provider

        raise LookupError(
            "Nenhum provider disponível atende às capacidades solicitadas."
        )
