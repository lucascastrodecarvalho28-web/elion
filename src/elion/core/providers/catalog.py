from dataclasses import dataclass

from elion.core.providers.base import BaseAIProvider
from elion.core.providers.capabilities import ProviderCapabilities
from elion.core.providers.metadata import ProviderMetadata
from elion.core.providers.metadata_registry import MetadataRegistry
from elion.core.usage.models import ProviderPricing
from elion.core.usage.pricing_registry import PricingRegistry


@dataclass(frozen=True)
class ProviderCatalogEntry:
    """Visão unificada das informações de um provider."""

    provider_id: str
    provider_name: str
    model_name: str
    capabilities: ProviderCapabilities
    metadata: ProviderMetadata | None
    pricing: ProviderPricing | None


class ProviderCatalog:
    """Consulta informações de providers em um único lugar."""

    def __init__(
        self,
        metadata_registry: MetadataRegistry,
        pricing_registry: PricingRegistry,
    ) -> None:
        if not isinstance(metadata_registry, MetadataRegistry):
            raise TypeError(
                "metadata_registry precisa ser um MetadataRegistry."
            )

        if not isinstance(pricing_registry, PricingRegistry):
            raise TypeError(
                "pricing_registry precisa ser um PricingRegistry."
            )

        self._metadata_registry = metadata_registry
        self._pricing_registry = pricing_registry

    def describe(self, provider: BaseAIProvider) -> ProviderCatalogEntry:
        """Retorna uma visão unificada das informações do provider."""

        if not isinstance(provider, BaseAIProvider):
            raise TypeError("provider precisa herdar de BaseAIProvider.")

        provider_id = provider.provider_id

        return ProviderCatalogEntry(
            provider_id=provider_id,
            provider_name=provider.provider_name,
            model_name=provider.model_name,
            capabilities=provider.capabilities,
            metadata=self._metadata_registry.get(provider_id),
            pricing=self._pricing_registry.get(provider_id),
        )
