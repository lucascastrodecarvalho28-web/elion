from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from elion.core.assistant import ElionAssistant
from elion.core.memory.enums import (
    InformationNature,
    MemoryCategory,
    MemoryStatus,
    PromotionDecision,
    SensitivityLevel,
    SourceType,
)
from elion.core.memory.governance import MemoryGovernanceResult
from elion.core.memory.proposals import MemoryProposalService
from elion.core.memory.sources import MemorySource
from elion.core.providers.base import BaseAIProvider


class FakeMemoryRepository:
    def __init__(self, error=None):
        self.saved = []
        self.save_calls = []
        self.error = error
        self.listed_owner_ids = []

    def save_memory(self, memory, version, sources=()):
        self.save_calls.append((memory, version, tuple(sources)))
        if self.error is not None:
            raise self.error
        self.saved.append((memory, version, tuple(sources)))

    def list_active_memories(self, owner_id):
        self.listed_owner_ids.append(owner_id)
        results = []
        for memory, version, _ in self.saved:
            if memory.owner_id != owner_id:
                continue
            if memory.status != MemoryStatus.ACTIVE:
                continue
            if memory.sensitivity == SensitivityLevel.CREDENTIALS:
                continue
            results.append((memory, version))
        return results


class FakeGovernance:
    def __init__(self, decision, reasons=("Motivo de teste.",)):
        self.result = MemoryGovernanceResult(decision, tuple(reasons))
        self.candidates = []

    def evaluate(self, candidate):
        self.candidates.append(candidate)
        return self.result


class ProposalTestProvider(BaseAIProvider):
    provider_name = "proposal-test"
    model_name = "test-model"

    def generate_response(self, message):
        return f"Resposta: {message}"

    def generate_conversation(self, messages):
        return f"Resposta: {messages[-1]['content']}"


def make_proposal_data(**overrides):
    owner_id = uuid4()
    source = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.CONVERSATION,
        source_reference="test:proposal",
    )
    data = {
        "owner_id": owner_id,
        "content": "Prefere respostas curtas.",
        "category": MemoryCategory.PREFERENCE,
        "nature": InformationNature.EXPLICIT,
        "sensitivity": SensitivityLevel.COMMON,
        "source": source,
        "confidence": 0.95,
    }
    data.update(overrides)
    return data


def test_valid_proposal_is_pending_and_not_listed_as_active():
    repository = FakeMemoryRepository()
    service = MemoryProposalService(repository=repository)
    data = make_proposal_data()

    result = service.propose(**data)

    assert len(repository.saved) == 1
    memory, version, sources = repository.saved[0]
    assert memory.memory_id == result.memory_id
    assert memory.status == MemoryStatus.PENDING
    assert memory.owner_id == data["owner_id"]
    assert memory.sensitivity == SensitivityLevel.COMMON
    assert memory.current_version_id == version.version_id
    assert version.version_id == result.version_id
    assert version.memory_id == result.memory_id
    assert version.version_number == 1
    assert version.content == data["content"]
    assert version.confidence == 0.95
    assert version.source_ids == (data["source"].source_id,)
    assert sources == (data["source"],)
    assert repository.list_active_memories(data["owner_id"]) == []


def test_credentials_is_rejected_without_saving():
    repository = FakeMemoryRepository()
    governance = FakeGovernance(PromotionDecision.CONFIRMATION_REQUIRED)
    service = MemoryProposalService(
        repository=repository,
        governance=governance,
    )
    data = make_proposal_data(sensitivity=SensitivityLevel.CREDENTIALS)

    with pytest.raises(ValueError, match="[Cc]redenciais"):
        service.propose(**data)

    assert repository.save_calls == []
    assert repository.saved == []
    assert governance.candidates == []


@pytest.mark.parametrize("invalid_owner", ["nao-e-uuid", None, 123])
def test_invalid_owner_is_rejected_without_saving(invalid_owner):
    repository = FakeMemoryRepository()
    service = MemoryProposalService(repository=repository)
    data = make_proposal_data(owner_id=invalid_owner)

    with pytest.raises(TypeError, match="owner_id precisa ser um UUID"):
        service.propose(**data)

    assert repository.save_calls == []
    assert repository.saved == []


def test_source_from_another_owner_is_rejected_without_saving():
    repository = FakeMemoryRepository()
    service = MemoryProposalService(repository=repository)
    owner_id = uuid4()
    foreign_source = MemorySource(
        owner_id=uuid4(),
        source_type=SourceType.CONVERSATION,
        source_reference="test:foreign-source",
    )
    data = make_proposal_data(
        owner_id=owner_id,
        source=foreign_source,
    )

    with pytest.raises(ValueError, match="mesmo proprietário"):
        service.propose(**data)

    assert repository.save_calls == []
    assert repository.saved == []


@pytest.mark.parametrize("content", ["", "   ", None])
def test_empty_content_is_rejected_without_saving(content):
    repository = FakeMemoryRepository()
    service = MemoryProposalService(repository=repository)
    data = make_proposal_data(content=content)

    with pytest.raises(ValueError, match="conteúdo da proposta"):
        service.propose(**data)

    assert repository.save_calls == []
    assert repository.saved == []


@pytest.mark.parametrize(
    "decision, reasons",
    [
        (PromotionDecision.REJECTED, ("O candidato já foi descartado.",)),
        (
            PromotionDecision.TEMPORARY_ONLY,
            ("Informação destinada apenas ao contexto temporário.",),
        ),
    ],
)
def test_governance_denied_result_does_not_save(decision, reasons):
    repository = FakeMemoryRepository()
    governance = FakeGovernance(decision, reasons)
    service = MemoryProposalService(
        repository=repository,
        governance=governance,
    )
    data = make_proposal_data()

    with pytest.raises(ValueError, match="governança"):
        service.propose(**data)

    assert len(governance.candidates) == 1
    assert repository.save_calls == []
    assert repository.saved == []


def test_repository_failure_propagates_and_leaves_nothing_saved():
    repository = FakeMemoryRepository(
        error=RuntimeError("Falha simulada no repositório."),
    )
    service = MemoryProposalService(repository=repository)
    data = make_proposal_data()

    with pytest.raises(RuntimeError, match="Falha simulada no repositório"):
        service.propose(**data)

    assert len(repository.save_calls) == 1
    assert repository.saved == []
    assert repository.list_active_memories(data["owner_id"]) == []


def test_optional_validity_is_validated_without_saving():
    repository = FakeMemoryRepository()
    service = MemoryProposalService(repository=repository)
    now = datetime.now(timezone.utc)
    data = make_proposal_data(
        valid_from=now,
        valid_until=now - timedelta(days=1),
    )

    with pytest.raises(ValueError, match="posterior a valid_from"):
        service.propose(**data)

    with pytest.raises(ValueError, match="fuso horário"):
        service.propose(
            **make_proposal_data(valid_until=datetime.now())
        )

    assert repository.save_calls == []
    assert repository.saved == []


def test_normal_conversation_without_explicit_call_does_not_create_memory():
    repository = FakeMemoryRepository()
    owner_id = uuid4()
    assistant = ElionAssistant(
        provider=ProposalTestProvider(),
        memory_repository=repository,
    )

    response = assistant.process_message(
        "Lembre que eu prefiro respostas curtas.",
        user_id=f"proposal-test-{uuid4()}",
        owner_id=owner_id,
    )

    assert response == "Resposta: Lembre que eu prefiro respostas curtas."
    assert repository.listed_owner_ids == [owner_id]
    assert repository.save_calls == []
    assert repository.saved == []
