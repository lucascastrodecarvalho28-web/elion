import pytest
import sys

from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from elion.core.usage.models import TokenUsage, ProviderPricing
from elion.core.usage.cost_calculator import calculate_cost


def test_calcula_custo_corretamente():
    usage = TokenUsage(100_000, 50_000)
    pricing = ProviderPricing(1.32, 3.96)

    resultado = calculate_cost(usage, pricing)

    assert resultado == pytest.approx(0.33)


def test_custo_zero_tokens():
    usage = TokenUsage(0, 0)
    pricing = ProviderPricing(1.32, 3.96)

    resultado = calculate_cost(usage, pricing)

    assert resultado == 0


def test_rejeita_tokens_negativos():
    usage = TokenUsage(-100, 50)
    pricing = ProviderPricing(1.32, 3.96)

    with pytest.raises(ValueError):
        calculate_cost(usage, pricing)


def test_rejeita_preco_entrada_negativo():
    usage = TokenUsage(100, 50)
    pricing = ProviderPricing(-1.32, 3.96)

    with pytest.raises(ValueError):
        calculate_cost(usage, pricing)


def test_rejeita_preco_saida_negativo():
    usage = TokenUsage(100, 50)
    pricing = ProviderPricing(1.32, -3.96)

    with pytest.raises(ValueError):
        calculate_cost(usage, pricing)