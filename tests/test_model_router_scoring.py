import pytest

from elion.core.providers.capabilities import ProviderCapabilities
from elion.core.providers.metadata import ProviderMetadata
from elion.core.providers.metadata_registry import MetadataRegistry
from elion.core.providers.mock import MockAIProvider
from elion.core.providers.catalog import ProviderCatalog, ProviderCatalogEntry
from elion.core.providers.latency import LatencyRegistry
from elion.core.usage.models import TokenUsage
from elion.core.usage.pricing_registry import PricingRegistry
from elion.core.usage.models import ProviderPricing
from elion.core.routing.model_router import ModelRouter
from elion.core.routing.scoring import ScoringWeights


class CatalogOverrideTestCatalog(ProviderCatalog):
    def __init__(
        self,
        metadata_registry,
        pricing_registry,
        capabilities_by_provider_id,
    ):
        super().__init__(
            metadata_registry=metadata_registry,
            pricing_registry=pricing_registry,
        )
        self._capabilities_by_provider_id = capabilities_by_provider_id

    def describe(self, provider):
        entry = super().describe(provider)
        return ProviderCatalogEntry(
            provider_id=entry.provider_id,
            provider_name=entry.provider_name,
            model_name=entry.model_name,
            capabilities=self._capabilities_by_provider_id.get(
                entry.provider_id,
                entry.capabilities,
            ),
            metadata=entry.metadata,
            pricing=entry.pricing,
        )


class ScoringTestProvider(MockAIProvider):
    def __init__(self, name, capabilities=None):
        self.provider_name = name
        self.model_name = "test-model"
        self._capabilities = (
            capabilities
            if capabilities is not None
            else ProviderCapabilities(vision=True)
        )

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


def create_router_com_catalogo(providers, capabilities_by_provider_id):
    metadata_registry = MetadataRegistry()
    pricing_registry = PricingRegistry()
    latency_registry = LatencyRegistry()

    catalog = CatalogOverrideTestCatalog(
        metadata_registry=metadata_registry,
        pricing_registry=pricing_registry,
        capabilities_by_provider_id=capabilities_by_provider_id,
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


def test_router_consulta_capabilities_pelo_catalogo():
    provider = ScoringTestProvider(
        "provider",
        ProviderCapabilities(vision=True),
    )

    router, pricing, latency = create_router_com_catalogo(
        [provider],
        {provider.provider_id: ProviderCapabilities(vision=False)},
    )
    _completar_metricas(provider, pricing, latency)

    with pytest.raises(LookupError):
        router.select_by_score(
            required_capabilities=["vision"],
            estimated_usage=TokenUsage(1000, 1000),
            weights=ScoringWeights(cost=0.5, latency=0.5),
        )


def test_router_aceita_capability_confirmada_pelo_catalogo():
    provider = ScoringTestProvider(
        "provider",
        ProviderCapabilities(vision=False),
    )

    router, pricing, latency = create_router_com_catalogo(
        [provider],
        {provider.provider_id: ProviderCapabilities(vision=True)},
    )
    _completar_metricas(provider, pricing, latency)

    selected = router.select_by_score(
        required_capabilities=["vision"],
        estimated_usage=TokenUsage(1000, 1000),
        weights=ScoringWeights(cost=0.5, latency=0.5),
    )

    assert selected is provider


def test_router_rejeita_pesos_invalidos():
    provider = ScoringTestProvider("provider")
    router, _, _ = create_router([provider])

    with pytest.raises(ValueError):
        router.select_by_score(
            required_capabilities=["vision"],
            estimated_usage=TokenUsage(1000, 1000),
            weights=ScoringWeights(cost=0.0, latency=0.0),
        )


def _completar_metricas(provider, pricing, latency, preco=1.0, latencia=100.0):
    pricing.register(
        provider.provider_id,
        ProviderPricing(preco, preco),
    )
    latency.record(provider.provider_id, latencia)


def test_router_seleciona_provider_com_capacidade_true():
    provider = ScoringTestProvider("provider")
    router, pricing, latency = create_router([provider])
    _completar_metricas(provider, pricing, latency)

    selected = router.select_by_score(
        required_capabilities=["vision"],
        estimated_usage=TokenUsage(1000, 1000),
        weights=ScoringWeights(cost=0.5, latency=0.5),
    )

    assert selected is provider


@pytest.mark.parametrize("valor", [1, "sim"])
def test_router_rejeita_capacidade_verdadeira_mas_nao_true(valor):
    provider = ScoringTestProvider(
        "provider",
        ProviderCapabilities(vision=valor),
    )
    router, pricing, latency = create_router([provider])
    _completar_metricas(provider, pricing, latency)

    with pytest.raises(LookupError):
        router.select_by_score(
            required_capabilities=["vision"],
            estimated_usage=TokenUsage(1000, 1000),
            weights=ScoringWeights(cost=0.5, latency=0.5),
        )


def test_router_prefere_true_a_verdadeiro_mas_nao_true_com_melhor_pontuacao():
    truthy = ScoringTestProvider(
        "truthy",
        ProviderCapabilities(vision=1),
    )
    exato = ScoringTestProvider(
        "exato",
        ProviderCapabilities(vision=True),
    )

    router, pricing, latency = create_router([truthy, exato])
    _completar_metricas(truthy, pricing, latency, preco=1.0, latencia=100.0)
    _completar_metricas(exato, pricing, latency, preco=10.0, latencia=500.0)

    selected = router.select_by_score(
        required_capabilities=["vision"],
        estimated_usage=TokenUsage(1000, 1000),
        weights=ScoringWeights(cost=0.5, latency=0.5),
    )

    assert selected is exato


@pytest.mark.parametrize("tools,seleciona", [(1, False), (True, True)])
def test_router_exige_true_em_todas_as_capacidades(tools, seleciona):
    provider = ScoringTestProvider(
        "provider",
        ProviderCapabilities(vision=True, tools=tools),
    )
    router, pricing, latency = create_router([provider])
    _completar_metricas(provider, pricing, latency)

    if seleciona:
        selected = router.select_by_score(
            required_capabilities=["vision", "tools"],
            estimated_usage=TokenUsage(1000, 1000),
            weights=ScoringWeights(cost=0.5, latency=0.5),
        )

        assert selected is provider
    else:
        with pytest.raises(LookupError):
            router.select_by_score(
                required_capabilities=["vision", "tools"],
                estimated_usage=TokenUsage(1000, 1000),
                weights=ScoringWeights(cost=0.5, latency=0.5),
            )


@pytest.mark.parametrize("valor", [False, None])
def test_router_continua_rejeitando_capacidade_false_ou_none(valor):
    provider = ScoringTestProvider(
        "provider",
        ProviderCapabilities(vision=valor),
    )
    router, pricing, latency = create_router([provider])
    _completar_metricas(provider, pricing, latency)

    with pytest.raises(LookupError):
        router.select_by_score(
            required_capabilities=["vision"],
            estimated_usage=TokenUsage(1000, 1000),
            weights=ScoringWeights(cost=0.5, latency=0.5),
        )


@pytest.mark.parametrize(
    "required_capabilities",
    ["vision", None, ("vision",)],
)
def test_router_rejeita_capacidades_que_nao_sao_lista(required_capabilities):
    provider = ScoringTestProvider("provider")
    router, pricing, latency = create_router([provider])
    _completar_metricas(provider, pricing, latency)

    with pytest.raises(TypeError, match="precisa ser uma lista"):
        router.select_by_score(
            required_capabilities=required_capabilities,
            estimated_usage=TokenUsage(1000, 1000),
            weights=ScoringWeights(cost=0.5, latency=0.5),
        )
