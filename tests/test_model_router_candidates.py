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


def create_router_with_metrics(providers, prices, latencies=None):
    pricing = PricingRegistry()
    latency_registry = LatencyRegistry()

    for provider in providers:
        pricing.register(
            provider.provider_id,
            prices[provider.provider_name],
        )

    if latencies:
        for provider in providers:
            if provider.provider_name in latencies:
                latency_registry.record(
                    provider.provider_id,
                    latencies[provider.provider_name],
                )

    catalog = ProviderCatalog(MetadataRegistry(), pricing)

    return ModelRouter(
        providers,
        catalog,
        latency_registry=latency_registry,
    )


def test_ordenacao_adaptativa_prioriza_menor_custo():
    cheap = CandidateProvider("cheap")
    expensive = CandidateProvider("expensive")

    router = create_router_with_metrics(
        [expensive, cheap],
        {
            "cheap": ProviderPricing(1.0, 1.0),
            "expensive": ProviderPricing(10.0, 10.0),
        },
    )

    profile = TaskProfile(
        complexity="simple",
        estimated_usage=TokenUsage(1000, 1000),
    )

    candidates = router.select_candidates_for_task_adaptive(profile)

    assert candidates == (cheap, expensive)


def test_ordenacao_adaptativa_prioriza_menor_latencia():
    slow = CandidateProvider("slow")
    fast = CandidateProvider("fast")

    router = create_router_with_metrics(
        [slow, fast],
        {
            "slow": ProviderPricing(1.0, 1.0),
            "fast": ProviderPricing(1.0, 1.0),
        },
        latencies={"slow": 800.0, "fast": 100.0},
    )

    profile = TaskProfile(urgency="high")

    candidates = router.select_candidates_for_task_adaptive(profile)

    assert candidates == (fast, slow)


def test_ordenacao_adaptativa_prioriza_melhor_equilibrio():
    worse = CandidateProvider("worse")
    best = CandidateProvider("best")

    router = create_router_with_metrics(
        [worse, best],
        {
            "worse": ProviderPricing(10.0, 10.0),
            "best": ProviderPricing(1.0, 1.0),
        },
        latencies={"worse": 800.0, "best": 100.0},
    )

    profile = TaskProfile(complexity="moderate")

    candidates = router.select_candidates_for_task_adaptive(profile)

    assert candidates == (best, worse)


def test_provider_sem_metricas_permanece_no_fallback():
    unmeasured = CandidateProvider("unmeasured")
    measured = CandidateProvider("measured")

    router = create_router_with_metrics(
        [unmeasured, measured],
        {
            "unmeasured": ProviderPricing(1.0, 1.0),
            "measured": ProviderPricing(1.0, 1.0),
        },
        latencies={"measured": 100.0},
    )

    profile = TaskProfile(urgency="high")

    candidates = router.select_candidates_for_task_adaptive(profile)

    assert candidates == (measured, unmeasured)


def test_select_for_task_retorna_primeiro_candidato_ordenado():
    expensive = CandidateProvider("expensive")
    cheap = CandidateProvider("cheap")

    router = create_router_with_metrics(
        [expensive, cheap],
        {
            "cheap": ProviderPricing(1.0, 1.0),
            "expensive": ProviderPricing(10.0, 10.0),
        },
    )

    profile = TaskProfile(
        complexity="simple",
        estimated_usage=TokenUsage(1000, 1000),
    )

    selected = router.select_for_task(profile)

    assert selected is cheap
