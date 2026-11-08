import pytest

from elion.core.providers.capabilities import ProviderCapabilities
from elion.core.providers.availability import (
    AvailabilityRegistry,
    AvailabilityStatus,
)
from elion.core.providers.catalog import ProviderCatalog
from elion.core.providers.metadata_registry import MetadataRegistry
from elion.core.providers.mock import MockAIProvider
from elion.core.routing.model_router import ModelRouter
from elion.core.routing.task_profile import TaskProfile
from elion.core.usage.models import ProviderPricing, TokenUsage
from elion.core.usage.pricing_registry import PricingRegistry


class TaskTestProvider(MockAIProvider):
    def __init__(self, name, capabilities):
        self.provider_name = name
        self.model_name = "test-model"
        self._capabilities = capabilities

    @property
    def capabilities(self):
        return self._capabilities


def create_router(providers, prices, availability_registry=None):
    pricing = PricingRegistry()

    for provider in providers:
        if provider.provider_name in prices:
            pricing.register(
                provider.provider_id,
                prices[provider.provider_name],
            )

    catalog = ProviderCatalog(
        metadata_registry=MetadataRegistry(),
        pricing_registry=pricing,
    )

    return ModelRouter(
        providers=providers,
        catalog=catalog,
        availability_registry=availability_registry,
    )


def test_select_for_task_seleciona_provider_compativel():
    provider = TaskTestProvider(
        "cheap",
        ProviderCapabilities(vision=True),
    )

    router = create_router(
        [provider],
        {"cheap": ProviderPricing(1.0, 1.0)},
    )

    profile = TaskProfile(
        complexity="simple",
        urgency="normal",
        budget_limit=0.50,
        required_capabilities=("vision",),
        estimated_usage=TokenUsage(1000, 2000),
    )

    selected = router.select_for_task(profile)

    assert selected is provider


def test_select_for_task_respeita_orcamento():
    provider = TaskTestProvider(
        "expensive",
        ProviderCapabilities(vision=True),
    )

    router = create_router(
        [provider],
        {"expensive": ProviderPricing(1000.0, 1000.0)},
    )

    profile = TaskProfile(
        complexity="simple",
        urgency="normal",
        budget_limit=0.001,
        required_capabilities=("vision",),
        estimated_usage=TokenUsage(1000, 2000),
    )

    with pytest.raises(LookupError):
        router.select_for_task(profile)


def test_select_for_task_rejeita_perfil_invalido():
    provider = TaskTestProvider(
        "valid",
        ProviderCapabilities(vision=True),
    )

    router = create_router(
        [provider],
        {"valid": ProviderPricing(1.0, 1.0)},
    )

    with pytest.raises(TypeError):
        router.select_for_task("perfil inválido")

def test_select_for_task_rejeita_capacidade_incompativel():
    provider = TaskTestProvider(
        "no-vision",
        ProviderCapabilities(vision=False),
    )

    router = create_router(
        [provider],
        {"no-vision": ProviderPricing(1.0, 1.0)},
    )

    profile = TaskProfile(
        required_capabilities=("vision",),
        estimated_usage=TokenUsage(1000, 2000),
    )

    with pytest.raises(LookupError):
        router.select_for_task(profile)


def test_select_for_task_rejeita_provider_indisponivel():
    provider = TaskTestProvider(
        "offline",
        ProviderCapabilities(vision=True),
    )

    availability = AvailabilityRegistry()
    availability.set_status(
        provider.provider_id,
        AvailabilityStatus.UNAVAILABLE,
    )

    router = create_router(
        [provider],
        {"offline": ProviderPricing(1.0, 1.0)},
        availability_registry=availability,
    )

    profile = TaskProfile(
        required_capabilities=("vision",),
        estimated_usage=TokenUsage(1000, 2000),
    )

    with pytest.raises(LookupError):
        router.select_for_task(profile)


def test_select_for_task_rejeita_preco_ausente_com_orcamento():
    provider = TaskTestProvider(
        "unknown-price",
        ProviderCapabilities(vision=True),
    )

    router = create_router([provider], {})

    profile = TaskProfile(
        budget_limit=1.0,
        required_capabilities=("vision",),
        estimated_usage=TokenUsage(1000, 2000),
    )

    with pytest.raises(LookupError):
        router.select_for_task(profile)



def test_select_for_task_speed_respeita_orcamento():
    provider = TaskTestProvider(
        "fast-expensive",
        ProviderCapabilities(vision=True),
    )

    router = create_router(
        [provider],
        {"fast-expensive": ProviderPricing(1000.0, 1000.0)},
    )

    profile = TaskProfile(
        complexity="complex",
        urgency="high",
        budget_limit=0.001,
        required_capabilities=("vision",),
        estimated_usage=TokenUsage(1000, 2000),
    )

    with pytest.raises(LookupError):
        router.select_for_task(profile)


def test_select_for_task_sem_orcamento_nao_exige_preco():
    provider = TaskTestProvider(
        "no-price",
        ProviderCapabilities(vision=True),
    )

    router = create_router([provider], {})

    profile = TaskProfile(
        budget_limit=None,
        required_capabilities=("vision",),
        estimated_usage=TokenUsage(1000, 2000),
    )

    selected = router.select_for_task(profile)

    assert selected is provider
