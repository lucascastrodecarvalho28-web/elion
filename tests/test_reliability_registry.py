from datetime import datetime, timezone

import pytest

from elion.core.reliability import (
    ReliabilityEvaluation,
    ReliabilityRegistry,
)


NOW = datetime(2026, 11, 9, tzinfo=timezone.utc)
REVIEWED_AT = datetime(2026, 11, 10, tzinfo=timezone.utc)


def make_evaluation(**overrides):
    values = {
        "provider_id": "openai:gpt-test",
        "model_version": "1.0",
        "category": "reasoning",
        "metric_name": "accuracy",
        "score": 0.92,
        "sample_count": 100,
        "benchmark_id": "TCI-IA",
        "benchmark_version": "0.1",
        "evaluated_at": NOW,
        "evidence_ref": "tci-ia:case-set-001",
        "status": "draft",
    }
    values.update(overrides)
    return ReliabilityEvaluation(**values)


def register_validated(registry, evaluation):
    registry.register(evaluation)
    return registry.validate(
        evaluation,
        reviewer_id="reviewer-001",
        review_ref="review:001",
        reviewed_at=REVIEWED_AT,
    )


def query(registry, **overrides):
    values = {
        "provider_id": "openai:gpt-test",
        "model_version": "1.0",
        "category": "reasoning",
        "metric_name": "accuracy",
        "benchmark_id": "TCI-IA",
        "benchmark_version": "0.1",
    }
    values.update(overrides)
    return registry.get_latest(**values)


def test_cria_avaliacao_como_draft_por_padrao():
    assert make_evaluation().status == "draft"


def test_rejeita_categoria_invalida():
    with pytest.raises(ValueError):
        make_evaluation(category="categoria_inexistente")


@pytest.mark.parametrize("score", [-0.1, 1.1])
def test_rejeita_pontuacao_fora_do_intervalo(score):
    with pytest.raises(ValueError):
        make_evaluation(score=score)


def test_rejeita_pontuacao_booleana():
    with pytest.raises(TypeError):
        make_evaluation(score=True)


def test_rejeita_amostra_nao_positiva():
    with pytest.raises(ValueError):
        make_evaluation(sample_count=0)


def test_rejeita_data_sem_fuso_horario():
    with pytest.raises(ValueError):
        make_evaluation(evaluated_at=datetime(2026, 11, 9))


def test_rejeita_estado_de_validacao_invalido():
    with pytest.raises(ValueError):
        make_evaluation(status="unknown")


def test_rejeita_avaliacao_validada_sem_dados_de_revisao():
    with pytest.raises(ValueError):
        make_evaluation(status="validated")


def test_rejeita_registro_direto_de_avaliacao_validada():
    registry = ReliabilityRegistry()
    evaluation = make_evaluation(
        status="validated",
        reviewed_by="reviewer",
        review_ref="review:001",
        reviewed_at=REVIEWED_AT,
    )

    with pytest.raises(ValueError):
        registry.register(evaluation)


def test_registra_e_valida_avaliacao():
    registry = ReliabilityRegistry()
    evaluation = make_evaluation()

    registry.register(evaluation)
    validated = registry.validate(
        evaluation,
        reviewer_id="reviewer-001",
        review_ref="review:001",
        reviewed_at=REVIEWED_AT,
    )

    assert validated.status == "validated"
    assert validated.reviewed_by == "reviewer-001"
    assert validated.review_ref == "review:001"
    assert query(registry) == validated


def test_preserva_avaliacao_original_no_historico():
    registry = ReliabilityRegistry()
    evaluation = make_evaluation()

    registry.register(evaluation)
    validated = registry.validate(
        evaluation,
        "reviewer-001",
        "review:001",
        REVIEWED_AT,
    )

    assert evaluation.status == "draft"
    assert validated.status == "validated"
    assert len(registry.get_all()) == 2


def test_nao_valida_avaliacao_nao_registrada():
    registry = ReliabilityRegistry()

    with pytest.raises(ValueError):
        registry.validate(
            make_evaluation(),
            "reviewer-001",
            "review:001",
            REVIEWED_AT,
        )


def test_nao_valida_avaliacao_mais_de_uma_vez():
    registry = ReliabilityRegistry()
    evaluation = make_evaluation()
    registry.register(evaluation)
    registry.validate(evaluation, "reviewer-001", "review:001", REVIEWED_AT)

    with pytest.raises(ValueError):
        registry.validate(
            evaluation,
            "reviewer-002",
            "review:002",
            REVIEWED_AT,
        )


def test_rejeita_avaliacao_duplicada():
    registry = ReliabilityRegistry()
    evaluation = make_evaluation()

    registry.register(evaluation)

    with pytest.raises(ValueError):
        registry.register(evaluation)


def test_historico_retorna_tupla():
    registry = ReliabilityRegistry()
    registry.register(make_evaluation())

    assert isinstance(registry.get_all(), tuple)


def test_rejeita_objeto_que_nao_seja_avaliacao():
    with pytest.raises(TypeError):
        ReliabilityRegistry().register("avaliação")


def test_consulta_padrao_ignora_drafts():
    registry = ReliabilityRegistry()
    registry.register(make_evaluation())

    assert query(registry) is None


def test_consulta_pode_buscar_drafts():
    registry = ReliabilityRegistry()
    draft = make_evaluation()
    registry.register(draft)

    assert query(registry, status="draft") == draft


def test_rejeitadas_nao_entram_na_consulta_padrao():
    registry = ReliabilityRegistry()
    rejected = make_evaluation(status="rejected")
    registry.register(rejected)

    assert query(registry) is None


def test_nao_confunde_versoes_de_modelo():
    registry = ReliabilityRegistry()
    register_validated(registry, make_evaluation())

    assert query(registry, model_version="2.0") is None


@pytest.mark.parametrize(
    ("metric_name", "benchmark_id", "benchmark_version"),
    [
        ("macro_f1", "TCI-IA", "0.1"),
        ("accuracy", "OUTRO", "0.1"),
        ("accuracy", "TCI-IA", "0.2"),
    ],
)
def test_nao_compara_metricas_ou_benchmarks_diferentes(
    metric_name, benchmark_id, benchmark_version
):
    registry = ReliabilityRegistry()
    register_validated(registry, make_evaluation())

    assert query(
        registry,
        metric_name=metric_name,
        benchmark_id=benchmark_id,
        benchmark_version=benchmark_version,
    ) is None


def test_retorna_avaliacao_validada_mais_recente():
    registry = ReliabilityRegistry()
    first = register_validated(registry, make_evaluation())
    second = make_evaluation(
        score=0.95,
        evaluated_at=datetime(2026, 11, 11, tzinfo=timezone.utc),
    )
    second = register_validated(registry, second)

    assert query(registry) == second
    assert first in registry.get_all()
