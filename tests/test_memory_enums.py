from elion.core.memory.enums import (
    CandidateDisposition,
    AuthorizationOperation,
    AuthorizationStatus,
    InformationNature,
    MemoryCategory,
    MemoryRelationType,
    MemoryStatus,
    PromotionDecision,
    SensitivityLevel,
    SourceType,
)


def test_categorias_de_memoria():
    assert len(MemoryCategory) == 9
    assert MemoryCategory.PROJECT.value == "project"


def test_naturezas_da_informacao():
    assert len(InformationNature) == 3
    assert InformationNature.INFERRED.value == "inferred"


def test_niveis_de_sensibilidade():
    assert len(SensitivityLevel) == 4
    assert SensitivityLevel.CREDENTIALS.value == "credentials"


def test_estados_da_memoria():
    assert len(MemoryStatus) == 6
    assert MemoryStatus.ACTIVE.value == "active"
    assert MemoryStatus.DELETED.value == "deleted"


def test_tipos_de_relacionamento():
    assert len(MemoryRelationType) == 5


def test_tipos_de_origem():
    assert len(SourceType) == 4


def test_decisoes_de_promocao():
    assert len(PromotionDecision) == 4
    assert (
        PromotionDecision.CONFIRMATION_REQUIRED.value
        == "confirmation_required"
    )


def test_operacoes_de_autorizacao():
    assert len(AuthorizationOperation) == 3


def test_estados_de_autorizacao():
    assert len(AuthorizationStatus) == 5


def test_enumeracoes_sao_compativeis_com_string():
    assert MemoryCategory.PROJECT == "project"
    assert SensitivityLevel.SENSITIVE == "sensitive"



def test_resultados_da_extracao():
    assert len(CandidateDisposition) == 3
    assert CandidateDisposition.CANDIDATE.value == "candidate"
    assert CandidateDisposition.TEMPORARY_CONTEXT.value == "temporary_context"
    assert CandidateDisposition.DISCARDED.value == "discarded"
