import pytest

from elion.core.routing.model_router import ModelRouter
from elion.core.routing.scoring import ScoringWeights
from elion.core.usage.models import TokenUsage


@pytest.fixture
def router():
    return object.__new__(ModelRouter)


@pytest.fixture
def arguments():
    return {
        "required_capabilities": ["vision"],
        "estimated_usage": TokenUsage(1000, 1000),
        "weights": ScoringWeights(cost=0.5, latency=0.5),
    }


def test_adaptive_seleciona_por_economia(router, arguments, monkeypatch):
    expected = object()

    def select(*args, **kwargs):
        return expected

    monkeypatch.setattr(router, "select_by_cost", select)

    result = router.select_adaptive(strategy="economy", **arguments)

    assert result is expected


def test_adaptive_seleciona_por_velocidade(router, arguments, monkeypatch):
    expected = object()

    def select(*args, **kwargs):
        return expected

    monkeypatch.setattr(router, "select_by_latency", select)

    result = router.select_adaptive(strategy="speed", **arguments)

    assert result is expected


def test_adaptive_seleciona_por_equilibrio(router, arguments, monkeypatch):
    expected = object()

    def select(*args, **kwargs):
        return expected

    monkeypatch.setattr(router, "select_by_score", select)

    result = router.select_adaptive(strategy="balanced", **arguments)

    assert result is expected


def test_adaptive_rejeita_estrategia_desconhecida(router, arguments):
    with pytest.raises(ValueError):
        router.select_adaptive(strategy="unknown", **arguments)
