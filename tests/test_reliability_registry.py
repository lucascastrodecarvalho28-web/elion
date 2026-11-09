from datetime import datetime, timezone

import pytest

from elion.core.reliability import (
    ReliabilityEvaluation,
    ReliabilityRegistry,
)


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
        "evaluated_at": datetime(2026, 11, 9, tzinfo=timezone.utc),
        "evidence_ref": "tci-ia:case-set-001",
        "status": "validated",
    }
    values.update(overrides)
    return ReliabilityEvaluation(**values)


def test_cria_avaliacao_valida():
    evaluation = make_evaluation()

    assert evaluation.provider_id == "openai:gpt-test"
    assert evaluation.score == 0.92
    assert evaluation.sample_count == 100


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
        make_evaluation(
            evaluated_at=datetime(2026, 11, 9)
        )


def test_registra_e_consulta_avaliacao():
    registry = ReliabilityRegistry()
    evaluation = make_evaluation()

    registry.register(evaluation)

    assert registry.get_latest(
        "openai:gpt-test",
        "1.0",
        "reasoning",
        "accuracy",
        "TCI-IA",
        "0.1",
    ) == evaluation


def test_preserva_historico_de_avaliacoes():
    registry = ReliabilityRegistry()
    first = make_evaluation()
    second = make_evaluation(
        score=0.95,
        evaluated_at=datetime(2026, 11, 10, tzinfo=timezone.utc),
    )

    registry.register(first)
    registry.register(second)

    assert len(registry.get_all()) == 2
    assert registry.get_latest(
        "openai:gpt-test",
        "1.0",
        "reasoning",
        "accuracy",
        "TCI-IA",
        "0.1",
    ) == second


def test_nao_confunde_versoes_de_modelo():
    registry = ReliabilityRegistry()
    evaluation = make_evaluation()

    registry.register(evaluation)

    assert registry.get_latest(
        "openai:gpt-test",
        "2.0",
        "reasoning",
        "accuracy",
        "TCI-IA",
        "0.1",
    ) is None


def test_nao_encontra_avaliacao_inexistente():
    registry = ReliabilityRegistry()

    assert registry.get_latest(
        "openai:gpt-test",
        "1.0",
        "coding",
        "accuracy",
        "TCI-IA",
        "0.1",
    ) is None


def test_rejeita_avaliacao_duplicada():
    registry = ReliabilityRegistry()
    evaluation = make_evaluation()

    registry.register(evaluation)

    with pytest.raises(ValueError):
        registry.register(evaluation)


def test_historico_nao_pode_ser_alterado_pelo_retorno():
    registry = ReliabilityRegistry()
    registry.register(make_evaluation())

    history = registry.get_all()

    assert isinstance(history, tuple)
    assert len(history) == 1


def test_rejeita_objeto_que_nao_seja_avaliacao():
    registry = ReliabilityRegistry()

    with pytest.raises(TypeError):
        registry.register("avaliação")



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
    registry.register(make_evaluation())

    assert registry.get_latest(
        "openai:gpt-test",
        "1.0",
        "reasoning",
        metric_name,
        benchmark_id,
        benchmark_version,
    ) is None



def test_nova_avaliacao_comeca_com_estado_draft():
    evaluation = make_evaluation(status="draft", evidence_ref=None)

    assert evaluation.status == "draft"


def test_rejeita_estado_de_validacao_invalido():
    with pytest.raises(ValueError):
        make_evaluation(status="unknown")


def test_rejeita_avaliacao_validada_sem_evidencia():
    with pytest.raises(ValueError):
        make_evaluation(status="validated", evidence_ref=None)


def test_consulta_padrao_retorna_apenas_avaliacoes_validadas():
    registry = ReliabilityRegistry()
    draft = make_evaluation(
        status="draft",
        evidence_ref=None,
    )
    validated = make_evaluation(
        score=0.95,
        evaluated_at=datetime(2026, 11, 10, tzinfo=timezone.utc),
    )

    registry.register(draft)
    registry.register(validated)

    result = registry.get_latest(
        "openai:gpt-test",
        "1.0",
        "reasoning",
        "accuracy",
        "TCI-IA",
        "0.1",
    )

    assert result == validated


def test_consulta_pode_buscar_avaliacoes_draft():
    registry = ReliabilityRegistry()
    draft = make_evaluation(
        status="draft",
        evidence_ref=None,
    )
    registry.register(draft)

    result = registry.get_latest(
        "openai:gpt-test",
        "1.0",
        "reasoning",
        "accuracy",
        "TCI-IA",
        "0.1",
        status="draft",
    )

    assert result == draft


def test_avaliacoes_rejeitadas_nao_entram_na_consulta_padrao():
    registry = ReliabilityRegistry()
    rejected = make_evaluation(status="rejected")
    registry.register(rejected)

    result = registry.get_latest(
        "openai:gpt-test",
        "1.0",
        "reasoning",
        "accuracy",
        "TCI-IA",
        "0.1",
    )

    assert result is None


def test_historico_preserva_avaliacoes_de_todos_os_estados():
    registry = ReliabilityRegistry()

    registry.register(make_evaluation(status="draft", evidence_ref=None))
    registry.register(make_evaluation(status="validated"))
    registry.register(make_evaluation(status="rejected"))

    assert len(registry.get_all()) == 3
