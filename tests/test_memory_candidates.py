from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from elion.core.memory.candidates import MemoryCandidate
from elion.core.memory.enums import (
    CandidateDisposition,
    InformationNature,
    MemoryCategory,
    PromotionDecision,
    SensitivityLevel,
)


@pytest.fixture
def candidate_data():
    return {
        "owner_id": uuid4(),
        "category": MemoryCategory.PROJECT,
        "nature": InformationNature.EXPLICIT,
        "sensitivity": SensitivityLevel.COMMON,
        "content": "O projeto ELION utiliza Python.",
        "source_id": uuid4(),
        "confidence": 0.95,
    }


def test_cria_candidato_valido(candidate_data):
    candidate = MemoryCandidate(**candidate_data)

    assert candidate.owner_id == candidate_data["owner_id"]
    assert candidate.content == candidate_data["content"]
    assert candidate.confidence == 0.95
    assert candidate.disposition == CandidateDisposition.CANDIDATE
    assert (
        candidate.promotion_decision
        == PromotionDecision.CONFIRMATION_REQUIRED
    )


def test_gera_identificador_automaticamente(candidate_data):
    candidate = MemoryCandidate(**candidate_data)

    assert candidate.candidate_id is not None


def test_rejeita_owner_id_invalido(candidate_data):
    candidate_data["owner_id"] = "usuario"

    with pytest.raises(TypeError):
        MemoryCandidate(**candidate_data)


def test_rejeita_categoria_invalida(candidate_data):
    candidate_data["category"] = "project"

    with pytest.raises(TypeError):
        MemoryCandidate(**candidate_data)


@pytest.mark.parametrize("content", ["", "   ", None])
def test_rejeita_conteudo_vazio(candidate_data, content):
    candidate_data["content"] = content

    with pytest.raises((TypeError, ValueError)):
        MemoryCandidate(**candidate_data)


@pytest.mark.parametrize("confidence", [-0.1, 1.1, float("nan"), float("inf"), -float("inf")])
def test_rejeita_confianca_invalida(candidate_data, confidence):
    candidate_data["confidence"] = confidence

    with pytest.raises(ValueError):
        MemoryCandidate(**candidate_data)


def test_rejeita_confianca_booleana(candidate_data):
    candidate_data["confidence"] = True

    with pytest.raises(TypeError):
        MemoryCandidate(**candidate_data)


def test_normaliza_confianca_inteira(candidate_data):
    candidate_data["confidence"] = 1

    candidate = MemoryCandidate(**candidate_data)

    assert candidate.confidence == 1.0
    assert isinstance(candidate.confidence, float)


def test_rejeita_credenciais(candidate_data):
    candidate_data["sensitivity"] = SensitivityLevel.CREDENTIALS

    with pytest.raises(ValueError):
        MemoryCandidate(**candidate_data)


def test_converte_memorias_relacionadas_para_tupla(candidate_data):
    memory_id = uuid4()
    candidate_data["related_memory_ids"] = [memory_id]

    candidate = MemoryCandidate(**candidate_data)

    assert candidate.related_memory_ids == (memory_id,)
    assert isinstance(candidate.related_memory_ids, tuple)


def test_rejeita_memoria_relacionada_invalida(candidate_data):
    candidate_data["related_memory_ids"] = ["id-invalido"]

    with pytest.raises(TypeError):
        MemoryCandidate(**candidate_data)


def test_rejeita_memorias_relacionadas_repetidas(candidate_data):
    memory_id = uuid4()
    candidate_data["related_memory_ids"] = [memory_id, memory_id]

    with pytest.raises(ValueError):
        MemoryCandidate(**candidate_data)


def test_rejeita_data_sem_fuso_horario(candidate_data):
    candidate_data["extracted_at"] = datetime.now()

    with pytest.raises(ValueError):
        MemoryCandidate(**candidate_data)


def test_rejeita_validade_anterior_a_extracao(candidate_data):
    candidate_data["extracted_at"] = datetime.now(timezone.utc)
    candidate_data["valid_until"] = (
        candidate_data["extracted_at"] - timedelta(days=1)
    )

    with pytest.raises(ValueError):
        MemoryCandidate(**candidate_data)


def test_aceita_validade_posterior_a_extracao(candidate_data):
    candidate_data["extracted_at"] = datetime.now(timezone.utc)
    candidate_data["valid_until"] = (
        candidate_data["extracted_at"] + timedelta(days=1)
    )

    candidate = MemoryCandidate(**candidate_data)

    assert candidate.valid_until > candidate.extracted_at


def test_candidato_e_imutavel(candidate_data):
    candidate = MemoryCandidate(**candidate_data)

    with pytest.raises(AttributeError):
        candidate.content = "Outro conteúdo"


def test_rejeita_promocao_automatica_de_informacao_inferida(candidate_data):
    candidate_data["nature"] = InformationNature.INFERRED
    candidate_data["promotion_decision"] = PromotionDecision.AUTOMATIC_APPROVED

    with pytest.raises(ValueError):
        MemoryCandidate(**candidate_data)


def test_rejeita_promocao_automatica_de_informacao_sensivel(candidate_data):
    candidate_data["sensitivity"] = SensitivityLevel.SENSITIVE
    candidate_data["promotion_decision"] = PromotionDecision.AUTOMATIC_APPROVED

    with pytest.raises(ValueError):
        MemoryCandidate(**candidate_data)


def test_aceita_informacao_inferida_com_confirmacao_necessaria(candidate_data):
    candidate_data["nature"] = InformationNature.INFERRED
    candidate_data["promotion_decision"] = PromotionDecision.CONFIRMATION_REQUIRED

    candidate = MemoryCandidate(**candidate_data)

    assert candidate.nature == InformationNature.INFERRED
    assert candidate.promotion_decision == PromotionDecision.CONFIRMATION_REQUIRED


def test_rejeita_extracted_at_none(candidate_data):
    candidate_data["extracted_at"] = None

    with pytest.raises(TypeError):
        MemoryCandidate(**candidate_data)


def test_rejeita_extracted_at_com_tipo_invalido(candidate_data):
    candidate_data["extracted_at"] = "2026-11-12"

    with pytest.raises(TypeError):
        MemoryCandidate(**candidate_data)
