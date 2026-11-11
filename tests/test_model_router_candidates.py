import pytest

from elion.core.providers.availability import (
    AvailabilityRegistry,
    AvailabilityStatus,
)
from elion.core.providers.capabilities import ProviderCapabilities
from elion.core.providers.catalog import ProviderCatalog
from elion.core.providers.metadata_registry import MetadataRegistry
from elion.core.providers.mock import MockAIProvider
from elion.core.routing.model_router import ModelRouter
from elion.core.routing.task_profile import TaskProfile
from elion.core.usage.models import ProviderPricing, TokenUsage
from elion.core.usage.pricing_registry import PricingRegistry


class CandidateProvider(MockAIProvider):
    def __init__(self, name, vision=True):
        self.provider_name = name
        self.model_name = "test-model"
        self._capabilities = ProviderCapabilities(vision=vision)

    @property
    def capabilities(self):
        return self._capabilities


@pytest.fixture
def providers():
    return [
        CandidateProvider("gemini"),
        CandidateProvider("deepseek"),
        CandidateProvider("incompatible", vision=False),
    ]


def create_router(providers, availability=None):
    pricing = PricingRegistry()

    for provider in providers:
        pricing.register(
            provider.provider_id,
            ProviderPricing(1.0, 1.0),
        )

    catalog = ProviderCatalog(
        MetadataRegistry(),
        pricing,
    )

    return ModelRouter(
        providers,
        catalog,
        availability_registry=availability,
    )


def test_retorna_providers_compativeis(providers):
    router = create_router(providers)
    profile = TaskProfile(required_capabilities=("vision",))

    candidates = router.select_candidates_for_task(profile)

    assert providers[0] in candidates
    assert providers[1] in candidates
    assert providers[2] not in candidates


def test_primeiro_candidato_e_selecao_atual(providers):
    router = create_router(providers)
    profile = TaskProfile(required_capabilities=("vision",))

    candidates = router.select_candidates_for_task(profile)
    selected = router.select_for_task(profile)

    assert candidates[0] is selected


def test_respeita_disponibilidade(providers):
    availability = AvailabilityRegistry()

    availability.set_status(
        providers[0].provider_id,
        AvailabilityStatus.UNAVAILABLE,
    )
    availability.set_status(
        providers[1].provider_id,
        AvailabilityStatus.AVAILABLE,
    )

    router = create_router(providers, availability)
    profile = TaskProfile(required_capabilities=("vision",))

    candidates = router.select_candidates_for_task(profile)

    assert providers[0] not in candidates
    assert providers[1] in candidates


def test_respeita_orcamento(providers):
    router = create_router(providers)
    profile = TaskProfile(
        required_capabilities=("vision",),
        budget_limit=0.0001,
        estimated_usage=TokenUsage(1000, 1000),
    )

    with pytest.raises(LookupError):
        router.select_candidates_for_task(profile)


def test_rejeita_perfil_invalido(providers):
    router = create_router(providers)

    with pytest.raises(TypeError):
        router.select_candidates_for_task("inválido")


def test_retorna_tupla(providers):
    router = create_router(providers)
    profile = TaskProfile(required_capabilities=("vision",))

    candidates = router.select_candidates_for_task(profile)

    assert isinstance(candidates, tuple)


def test_sem_registro_de_disponibilidade_preserva_comportamento(providers):
    router = create_router(providers)
    profile = TaskProfile(required_capabilities=("vision",))

    candidates = router.select_candidates_for_task(profile)

    assert providers[0] in candidates
    assert providers[1] in candidates
