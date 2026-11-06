import sys
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

import pytest

from elion.core.usage.models import ProviderPricing, TokenUsage
from elion.core.usage.pricing_registry import PricingRegistry


def test_cadastra_e_consulta_preco():
    registry = PricingRegistry()
    pricing = ProviderPricing(1.32, 3.96)

    registry.register("deepseek:deepseek-v4-pro", pricing)

    assert registry.get("deepseek:deepseek-v4-pro") == pricing


def test_atualiza_preco_cadastrado():
    registry = PricingRegistry()

    registry.register("deepseek:modelo", ProviderPricing(1.0, 2.0))
    novo_preco = ProviderPricing(3.0, 4.0)
    registry.register("deepseek:modelo", novo_preco)

    assert registry.get("deepseek:modelo") == novo_preco


def test_modelos_mantem_precos_independentes():
    registry = PricingRegistry()
    primeiro = ProviderPricing(1.0, 2.0)
    segundo = ProviderPricing(3.0, 4.0)

    registry.register("provider:modelo-a", primeiro)
    registry.register("provider:modelo-b", segundo)

    assert registry.get("provider:modelo-a") == primeiro
    assert registry.get("provider:modelo-b") == segundo


def test_calcula_custo_com_preco_cadastrado():
    registry = PricingRegistry()
    registry.register(
        "deepseek:modelo",
        ProviderPricing(1.32, 3.96),
    )

    usage = TokenUsage(1_000_000, 500_000)
    resultado = registry.calculate("deepseek:modelo", usage)

    assert resultado == pytest.approx(3.30)


def test_retorna_none_quando_nao_existe_preco():
    registry = PricingRegistry()
    usage = TokenUsage(100_000, 50_000)

    assert registry.get("provider:modelo") is None
    assert registry.calculate("provider:modelo", usage) is None


def test_rejeita_identificador_vazio():
    registry = PricingRegistry()

    with pytest.raises(ValueError):
        registry.register("", ProviderPricing(1.0, 2.0))


def test_rejeita_preco_invalido():
    registry = PricingRegistry()

    with pytest.raises(TypeError):
        registry.register("provider:modelo", "preco-invalido")
