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


@pytest.mark.parametrize(
    "input_tokens,output_tokens",
    [
        (True, 50),
        (100, True),
        (1.5, 50),
        (100, 1.5),
        ("100", 50),
        (100, None),
    ],
)
def test_rejeita_tokens_nao_inteiros(input_tokens, output_tokens):
    usage = TokenUsage(input_tokens, output_tokens)
    pricing = ProviderPricing(1.32, 3.96)

    with pytest.raises(TypeError):
        calculate_cost(usage, pricing)


@pytest.mark.parametrize(
    "input_price,output_price",
    [
        (True, 3.96),
        (1.32, True),
        ("1.32", 3.96),
        (1.32, None),
    ],
)
def test_rejeita_precos_nao_numericos(input_price, output_price):
    usage = TokenUsage(100, 50)
    pricing = ProviderPricing(input_price, output_price)

    with pytest.raises(TypeError):
        calculate_cost(usage, pricing)


@pytest.mark.parametrize(
    "input_price,output_price",
    [
        (float("inf"), 3.96),
        (1.32, float("inf")),
        (float("nan"), 3.96),
        (1.32, float("nan")),
        (float("-inf"), 3.96),
        (1.32, float("-inf")),
    ],
)
def test_rejeita_precos_nao_finitos(input_price, output_price):
    usage = TokenUsage(100, 50)
    pricing = ProviderPricing(input_price, output_price)

    with pytest.raises(ValueError):
        calculate_cost(usage, pricing)


def test_preco_inteiro_e_zero_continuam_validos():
    assert calculate_cost(
        TokenUsage(1_000_000, 1_000_000),
        ProviderPricing(2, 4),
    ) == 6
    assert calculate_cost(
        TokenUsage(100, 50),
        ProviderPricing(0, 0),
    ) == 0