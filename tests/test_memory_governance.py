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
from elion.core.memory.governance import (
    MemoryGovernance,
    MemoryGovernanceResult,
    MemoryPromotionPolicy,
)


@pytest.fixture
def candidate_data():
    return {
        "owner_id": uuid4(),
        "category": MemoryCategory.PREFERENCE,
        "nature": InformationNature.EXPLICIT,
        "sensitivity": SensitivityLevel.COMMON,
        "content": "Prefere respostas em português.",
        "source_id": uuid4(),
        "confidence": 1.0,
    }


def test_candidato_comum_exige_confirmacao_na_v01(candidate_data):
    candidate = MemoryCandidate(**candidate_data)

    result = MemoryGovernance().evaluate(candidate)

    assert result.decision == PromotionDecision.CONFIRMATION_REQUIRED
    assert any("não está disponível" in reason for reason in result.reasons)


def test_informacao_inferida_exige_confirmacao(candidate_data):
    candidate_data["nature"] = InformationNature.INFERRED
    candidate = MemoryCandidate(**candidate_data)

    result = MemoryGovernance().evaluate(candidate)

    assert result.decision == PromotionDecision.CONFIRMATION_REQUIRED
    assert any("inferidas" in reason for reason in result.reasons)


def test_informacao_pessoal_exige_confirmacao(candidate_data):
    candidate_data["sensitivity"] = SensitivityLevel.PERSONAL
    candidate = MemoryCandidate(**candidate_data)

    result = MemoryGovernance().evaluate(candidate)

    assert result.decision == PromotionDecision.CONFIRMATION_REQUIRED
    assert any("classificação" in reason for reason in result.reasons)


def test_informacao_sensivel_exige_confirmacao(candidate_data):
    candidate_data["sensitivity"] = SensitivityLevel.SENSITIVE
    candidate = MemoryCandidate(**candidate_data)

    result = MemoryGovernance().evaluate(candidate)

    assert result.decision == PromotionDecision.CONFIRMATION_REQUIRED


def test_contexto_temporario_permanece_temporario(candidate_data):
    candidate_data["disposition"] = CandidateDisposition.TEMPORARY_CONTEXT
    candidate = MemoryCandidate(**candidate_data)

    result = MemoryGovernance().evaluate(candidate)

    assert result.decision == PromotionDecision.TEMPORARY_ONLY


def test_candidato_descartado_e_rejeitado(candidate_data):
    candidate_data["disposition"] = CandidateDisposition.DISCARDED
    candidate = MemoryCandidate(**candidate_data)

    result = MemoryGovernance().evaluate(candidate)

    assert result.decision == PromotionDecision.REJECTED


def test_candidato_previamente_rejeitado_permanece_rejeitado(candidate_data):
    candidate_data["promotion_decision"] = PromotionDecision.REJECTED
    candidate = MemoryCandidate(**candidate_data)

    result = MemoryGovernance().evaluate(candidate)

    assert result.decision == PromotionDecision.REJECTED


def test_rejeita_entrada_que_nao_seja_candidato():
    with pytest.raises(TypeError):
        MemoryGovernance().evaluate("informação")


def test_resultado_e_imutavel():
    result = MemoryGovernanceResult(
        decision=PromotionDecision.CONFIRMATION_REQUIRED,
        reasons=("Confirmação necessária.",),
    )

    with pytest.raises(AttributeError):
        result.decision = PromotionDecision.REJECTED


def test_politica_padrao_mantem_promocao_automatica_desabilitada():
    policy = MemoryPromotionPolicy()

    assert policy.automatic_promotion_enabled is False
