import pytest

from elion.core.providers.availability import (
    AvailabilityRegistry,
    AvailabilityStatus,
)
from elion.core.providers.capabilities import ProviderCapabilities
from elion.core.providers.catalog import ProviderCatalog
from elion.core.providers.latency import LatencyRegistry
from elion.core.providers.metadata_registry import MetadataRegistry
from elion.core.providers.mock import MockAIProvider
from elion.core.routing.model_router import ModelRouter
from elion.core.usage.pricing_registry import PricingRegistry


class LatencyTestProvider(MockAIProvider):
    def __init__(self, name):
        self.provider_name = name
        self.model_name = "test-model"

    @property
    def capabilities(self):
        return ProviderCapabilities(vision=True)


def create_router(providers, latency, availability=None):
    catalog = ProviderCatalog(
        metadata_registry=MetadataRegistry(),
        pricing_registry=PricingRegistry(),
    )

    return ModelRouter(
        providers=providers,
        catalog=catalog,
        availability_registry=availability,
        latency_registry=latency,
    )


def test_router_seleciona_provider_mais_rapido():
    slow = LatencyTestProvider("slow")
    fast = LatencyTestProvider("fast")

    latency = LatencyRegistry()
    latency.record(slow.provider_id, 500.0)
    latency.record(fast.provider_id, 100.0)

    router = create_router([slow, fast], latency)

    assert router.select_by_latency(["vision"]) is fast


def test_router_ignora_provider_sem_medicoes():
    unknown = LatencyTestProvider("unknown")
    measured = LatencyTestProvider("measured")

    latency = LatencyRegistry()
    latency.record(measured.provider_id, 200.0)

    router = create_router([unknown, measured], latency)

    assert router.select_by_latency(["vision"]) is measured


def test_router_respeita_disponibilidade():
    unavailable = LatencyTestProvider("unavailable")
    available = LatencyTestProvider("available")

    latency = LatencyRegistry()
    latency.record(unavailable.provider_id, 50.0)
    latency.record(available.provider_id, 200.0)

    availability = AvailabilityRegistry()
    availability.set_status(
        unavailable.provider_id,
        AvailabilityStatus.UNAVAILABLE,
    )
    availability.set_status(
        available.provider_id,
        AvailabilityStatus.AVAILABLE,
    )

    router = create_router([unavailable, available], latency, availability)

    assert router.select_by_latency(["vision"]) is available


def test_router_rejeita_ausencia_de_medicoes():
    provider = LatencyTestProvider("unknown")

    router = create_router([provider], LatencyRegistry())

    with pytest.raises(LookupError):
        router.select_by_latency(["vision"])


def test_router_rejeita_ausencia_de_provider_compativel():
    provider = LatencyTestProvider("measured")

    latency = LatencyRegistry()
    latency.record(provider.provider_id, 100.0)

    router = create_router([provider], latency)

    with pytest.raises(LookupError):
        router.select_by_latency(["audio_input"])


def test_router_seleciona_menor_media_de_latencia():
    provider_a = LatencyTestProvider("provider-a")
    provider_b = LatencyTestProvider("provider-b")

    latency = LatencyRegistry()
    latency.record(provider_a.provider_id, 100.0)
    latency.record(provider_a.provider_id, 500.0)
    latency.record(provider_b.provider_id, 250.0)

    router = create_router([provider_a, provider_b], latency)

    assert router.select_by_latency(["vision"]) is provider_b


@pytest.mark.parametrize(
    "required_capabilities",
    ["vision", None, ("vision",)],
)
def test_router_rejeita_capacidades_que_nao_sao_lista(required_capabilities):
    provider = LatencyTestProvider("provider")

    latency = LatencyRegistry()
    latency.record(provider.provider_id, 100.0)

    router = create_router([provider], latency)

    with pytest.raises(TypeError, match="precisa ser uma lista"):
        router.select_by_latency(required_capabilities)
