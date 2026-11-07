import pytest

from elion.core.routing.scoring import (
    ModelMetrics,
    ScoringWeights,
    score_models,
)


def test_seleciona_modelo_com_menor_custo():
    models = [
        ModelMetrics("expensive:model", cost=0.10, latency_ms=100),
        ModelMetrics("cheap:model", cost=0.01, latency_ms=100),
    ]

    result = score_models(
        models,
        ScoringWeights(cost=1.0, latency=0.0),
    )

    assert result[0].provider_id == "cheap:model"


def test_seleciona_modelo_com_menor_latencia():
    models = [
        ModelMetrics("slow:model", cost=0.01, latency_ms=500),
        ModelMetrics("fast:model", cost=0.01, latency_ms=100),
    ]

    result = score_models(
        models,
        ScoringWeights(cost=0.0, latency=1.0),
    )

    assert result[0].provider_id == "fast:model"


def test_estrategia_equilibrada_considera_custo_e_latencia():
    models = [
        ModelMetrics("cheap-slow:model", cost=0.01, latency_ms=500),
        ModelMetrics("expensive-fast:model", cost=0.10, latency_ms=100),
        ModelMetrics("balanced:model", cost=0.05, latency_ms=300),
    ]

    result = score_models(models, ScoringWeights(cost=0.5, latency=0.5))

    assert result[0].provider_id == "balanced:model"


def test_pesos_personalizados_alteram_a_classificacao():
    models = [
        ModelMetrics("cheap:model", cost=0.01, latency_ms=500),
        ModelMetrics("fast:model", cost=0.10, latency_ms=100),
    ]

    economical = score_models(
        models,
        ScoringWeights(cost=0.9, latency=0.1),
    )
    fast = score_models(
        models,
        ScoringWeights(cost=0.1, latency=0.9),
    )

    assert economical[0].provider_id == "cheap:model"
    assert fast[0].provider_id == "fast:model"


def test_pontuacoes_sao_normalizadas_entre_zero_e_um():
    models = [
        ModelMetrics("a:model", cost=0.01, latency_ms=100),
        ModelMetrics("b:model", cost=0.10, latency_ms=500),
    ]

    result = score_models(models, ScoringWeights())

    assert all(0.0 <= item.score <= 1.0 for item in result)


def test_metricas_iguais_nao_dividem_por_zero():
    models = [
        ModelMetrics("a:model", cost=0.05, latency_ms=200),
        ModelMetrics("b:model", cost=0.05, latency_ms=200),
    ]

    result = score_models(models, ScoringWeights())

    assert result[0].score == result[1].score


def test_empate_e_resolvido_pelo_identificador():
    models = [
        ModelMetrics("zeta:model", cost=0.05, latency_ms=200),
        ModelMetrics("alpha:model", cost=0.05, latency_ms=200),
    ]

    result = score_models(models, ScoringWeights())

    assert result[0].provider_id == "alpha:model"


def test_rejeita_lista_vazia():
    with pytest.raises(ValueError):
        score_models([], ScoringWeights())


def test_rejeita_pesos_negativos():
    with pytest.raises(ValueError):
        ScoringWeights(cost=-0.1, latency=1.1)


def test_rejeita_pesos_com_soma_zero():
    with pytest.raises(ValueError):
        ScoringWeights(cost=0.0, latency=0.0)


def test_rejeita_custo_negativo():
    with pytest.raises(ValueError):
        ModelMetrics("provider:model", cost=-0.01, latency_ms=100)


def test_rejeita_latencia_negativa():
    with pytest.raises(ValueError):
        ModelMetrics("provider:model", cost=0.01, latency_ms=-100)


def test_rejeita_metricas_ausentes_em_criterio_utilizado():
    models = [
        ModelMetrics("provider:model", cost=0.01, latency_ms=None),
    ]

    with pytest.raises(ValueError):
        score_models(models, ScoringWeights(cost=0.5, latency=0.5))


def test_permite_metrica_ausente_quando_peso_e_zero():
    models = [
        ModelMetrics("provider:model", cost=0.01, latency_ms=None),
    ]

    result = score_models(
        models,
        ScoringWeights(cost=1.0, latency=0.0),
    )

    assert result[0].provider_id == "provider:model"


def test_rejeita_identificador_vazio():
    with pytest.raises(ValueError):
        ModelMetrics(" ", cost=0.01, latency_ms=100)


def test_rejeita_identificadores_duplicados():
    models = [
        ModelMetrics("same:model", cost=0.01, latency_ms=100),
        ModelMetrics("same:model", cost=0.02, latency_ms=200),
    ]

    with pytest.raises(ValueError):
        score_models(models, ScoringWeights())
