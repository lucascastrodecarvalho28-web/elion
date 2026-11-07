import pytest

from elion.core.providers.capabilities import ProviderCapabilities
from elion.core.providers.metadata import ProviderMetadata
from elion.core.providers.metadata_registry import MetadataRegistry
from elion.core.providers.mock import MockAIProvider
from elion.core.providers.catalog import ProviderCatalog
from elion.core.providers.latency import LatencyRegistry
from elion.core.usage.models import TokenUsage
from elion.core.usage.pricing_registry import PricingRegistry
from elion.core.usage.models import ProviderPricing
from elion.core.routing.model_router import ModelRouter
from elion.core.routing.scoring import ScoringWeights


class ScoringTestProvider(MockAIProvider):
    def __init__(self, name):
        self.provider_name = name
        self.model_name = "test-model"
        self._capabilities = ProviderCapabilities(vision=True)

    @property
    def capabilities(self):
        return self._capabilities


def create_router(providers):
    metadata_registry = MetadataRegistry()
    pricing_registry = PricingRegistry()
    latency_registry = LatencyRegistry()

    catalog = ProviderCatalog(
        metadata_registry=metadata_registry,
        pricing_registry=pricing_registry,
    )

    for provider in providers:
        metadata_registry.register(
            provider.provider_id,
            ProviderMetadata(display_name=provider.provider_name),
        )

    return ModelRouter(
        providers=providers,
        catalog=catalog,
        latency_registry=latency_registry,
    ), pricing_registry, latency_registry


def test_router_seleciona_provider_com_melhor_pontuacao():
    cheap = ScoringTestProvider("cheap")
    fast = ScoringTestProvider("fast")

    router, pricing, latency = create_router([cheap, fast])

    pricing.register(
        cheap.provider_id,
        ProviderPricing(1.0, 1.0),
    )
    pricing.register(
        fast.provider_id,
        ProviderPricing(10.0, 10.0),
    )

    latency.record(cheap.provider_id, 500.0)
    latency.record(fast.provider_id, 100.0)

    selected = router.select_by_score(
        required_capabilities=["vision"],
        estimated_usage=TokenUsage(1000, 1000),
        weights=ScoringWeights(cost=0.8, latency=0.2),
    )

    assert selected is cheap


def test_router_ignora_provider_sem_latencia():
    incomplete = ScoringTestProvider("incomplete")
    complete = ScoringTestProvider("complete")

    router, pricing, latency = create_router([incomplete, complete])

    for provider in [incomplete, complete]:
        pricing.register(
            provider.provider_id,
            ProviderPricing(1.0, 1.0),
        )

    latency.record(complete.provider_id, 100.0)

    selected = router.select_by_score(
        required_capabilities=["vision"],
        estimated_usage=TokenUsage(1000, 1000),
        weights=ScoringWeights(cost=0.5, latency=0.5),
    )

    assert selected is complete


def test_router_rejeita_pesos_invalidos():
    provider = ScoringTestProvider("provider")
    router, _, _ = create_router([provider])

    with pytest.raises(ValueError):
        router.select_by_score(
            required_capabilities=["vision"],
            estimated_usage=TokenUsage(1000, 1000),
            weights=ScoringWeights(cost=0.0, latency=0.0),
        )
