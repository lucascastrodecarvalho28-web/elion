import pytest

from elion.core.providers.capabilities import ProviderCapabilities
from elion.core.providers.catalog import ProviderCatalog
from elion.core.providers.metadata_registry import MetadataRegistry
from elion.core.providers.mock import MockAIProvider
from elion.core.routing.model_router import ModelRouter
from elion.core.usage.models import ProviderPricing, TokenUsage
from elion.core.usage.pricing_registry import PricingRegistry


class CostTestProvider(MockAIProvider):
    def __init__(self, name, capabilities):
        self.provider_name = name
        self.model_name = "test-model"
        self._capabilities = capabilities

    @property
    def capabilities(self):
        return self._capabilities


def create_router(providers, pricing_registry):
    catalog = ProviderCatalog(
        metadata_registry=MetadataRegistry(),
        pricing_registry=pricing_registry,
    )

    return ModelRouter(
        providers=providers,
        catalog=catalog,
    )


def test_router_seleciona_provider_de_menor_custo():
    expensive = CostTestProvider(
        "expensive",
        ProviderCapabilities(vision=True),
    )
    cheap = CostTestProvider(
        "cheap",
        ProviderCapabilities(vision=True),
    )

    pricing = PricingRegistry()
    pricing.register(
        expensive.provider_id,
        ProviderPricing(
            input_price_per_million=10.0,
            output_price_per_million=10.0,
        ),
    )
    pricing.register(
        cheap.provider_id,
        ProviderPricing(
            input_price_per_million=1.0,
            output_price_per_million=2.0,
        ),
    )

    router = create_router([expensive, cheap], pricing)

    selected = router.select_by_cost(
        required_capabilities=["vision"],
        estimated_usage=TokenUsage(
            input_tokens=1_000_000,
            output_tokens=1_000_000,
        ),
    )

    assert selected is cheap


def test_router_nao_considera_provider_sem_capacidade_exigida():
    incompatible = CostTestProvider(
        "incompatible",
        ProviderCapabilities(vision=False),
    )
    compatible = CostTestProvider(
        "compatible",
        ProviderCapabilities(vision=True),
    )

    pricing = PricingRegistry()
    pricing.register(
        incompatible.provider_id,
        ProviderPricing(0.1, 0.1),
    )
    pricing.register(
        compatible.provider_id,
        ProviderPricing(5.0, 5.0),
    )

    router = create_router([incompatible, compatible], pricing)

    selected = router.select_by_cost(
        required_capabilities=["vision"],
        estimated_usage=TokenUsage(1000, 1000),
    )

    assert selected is compatible


def test_router_pula_provider_sem_preco_e_avalia_os_seguintes():
    priced = CostTestProvider(
        "priced",
        ProviderCapabilities(vision=True),
    )
    unpriced = CostTestProvider(
        "unpriced",
        ProviderCapabilities(vision=True),
    )

    pricing = PricingRegistry()
    pricing.register(
        priced.provider_id,
        ProviderPricing(1.0, 1.0),
    )

    router = create_router([priced, unpriced], pricing)

    selected = router.select_by_cost(
        required_capabilities=["vision"],
        estimated_usage=TokenUsage(1000, 1000),
    )

    assert selected is priced


def test_router_pula_provider_sem_preco_que_vem_antes():
    unpriced = CostTestProvider(
        "unpriced",
        ProviderCapabilities(vision=True),
    )
    priced = CostTestProvider(
        "priced",
        ProviderCapabilities(vision=True),
    )

    pricing = PricingRegistry()
    pricing.register(
        priced.provider_id,
        ProviderPricing(1.0, 1.0),
    )

    router = create_router([unpriced, priced], pricing)

    selected = router.select_by_cost(
        required_capabilities=["vision"],
        estimated_usage=TokenUsage(1000, 1000),
    )

    assert selected is priced


def test_router_rejeita_quando_so_provider_com_preco_e_incompativel():
    unpriced = CostTestProvider(
        "unpriced",
        ProviderCapabilities(vision=True),
    )
    priced_incompatible = CostTestProvider(
        "priced-incompatible",
        ProviderCapabilities(vision=False),
    )

    pricing = PricingRegistry()
    pricing.register(
        priced_incompatible.provider_id,
        ProviderPricing(1.0, 1.0),
    )

    router = create_router([unpriced, priced_incompatible], pricing)

    with pytest.raises(LookupError):
        router.select_by_cost(
            required_capabilities=["vision"],
            estimated_usage=TokenUsage(1000, 1000),
        )


def test_router_rejeita_ausencia_de_providers_com_precos():
    provider = CostTestProvider(
        "unpriced",
        ProviderCapabilities(vision=True),
    )

    router = create_router([provider], PricingRegistry())

    with pytest.raises(LookupError):
        router.select_by_cost(
            required_capabilities=["vision"],
            estimated_usage=TokenUsage(1000, 1000),
        )


def test_router_rejeita_estimativa_de_uso_invalida():
    provider = CostTestProvider(
        "provider",
        ProviderCapabilities(vision=True),
    )

    pricing = PricingRegistry()
    pricing.register(
        provider.provider_id,
        ProviderPricing(1.0, 1.0),
    )

    router = create_router([provider], pricing)

    with pytest.raises(TypeError):
        router.select_by_cost(
            required_capabilities=["vision"],
            estimated_usage="inválido",
        )


@pytest.mark.parametrize(
    "required_capabilities",
    ["vision", ("vision",)],
)
def test_router_rejeita_capacidades_que_nao_sao_lista(required_capabilities):
    provider = CostTestProvider(
        "provider",
        ProviderCapabilities(vision=True),
    )

    pricing = PricingRegistry()
    pricing.register(
        provider.provider_id,
        ProviderPricing(1.0, 1.0),
    )

    router = create_router([provider], pricing)

    with pytest.raises(TypeError, match="precisa ser uma lista"):
        router.select_by_cost(
            required_capabilities=required_capabilities,
            estimated_usage=TokenUsage(1000, 1000),
        )
