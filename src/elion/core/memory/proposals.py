from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from elion.core.memory.candidates import MemoryCandidate
from elion.core.memory.enums import (
    InformationNature,
    MemoryCategory,
    MemoryStatus,
    PromotionDecision,
    SensitivityLevel,
)
from elion.core.memory.governance import MemoryGovernance
from elion.core.memory.models import Memory
from elion.core.memory.repository import MemoryRepository
from elion.core.memory.sources import MemorySource
from elion.core.memory.versions import MemoryVersion


@dataclass(frozen=True)
class MemoryProposalResult:
    """Identificadores de uma memória pendente proposta."""

    memory_id: UUID
    version_id: UUID


class MemoryProposalService:
    """Cria propostas de memória pendentes, sem autorizar ou ativar."""

    def __init__(
        self,
        repository: MemoryRepository,
        governance: MemoryGovernance | None = None,
    ):
        self.repository = repository
        self.governance = governance or MemoryGovernance()

    @staticmethod
    def _validate_optional_datetime(value, field_name: str) -> None:
        if value is None:
            return

        if not isinstance(value, datetime):
            raise TypeError(f"{field_name} precisa ser um datetime.")

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} precisa possuir fuso horário.")

    def propose(
        self,
        *,
        owner_id: UUID,
        content: str,
        category: MemoryCategory,
        nature: InformationNature,
        sensitivity: SensitivityLevel,
        source: MemorySource,
        confidence: float,
        valid_from: datetime | None = None,
        valid_until: datetime | None = None,
    ) -> MemoryProposalResult:
        """Propõe uma memória nova, sempre pendente e sem ativação."""

        if not isinstance(owner_id, UUID):
            raise TypeError("owner_id precisa ser um UUID.")

        if not isinstance(content, str) or not content.strip():
            raise ValueError("O conteúdo da proposta não pode ser vazio.")

        if not isinstance(source, MemorySource):
            raise TypeError("source precisa ser MemorySource.")

        if source.owner_id != owner_id:
            raise ValueError(
                "A fonte precisa pertencer ao mesmo proprietário da memória."
            )

        if not isinstance(sensitivity, SensitivityLevel):
            raise TypeError("sensitivity precisa ser SensitivityLevel.")

        if sensitivity == SensitivityLevel.CREDENTIALS:
            raise ValueError(
                "Credenciais não podem ser propostas como memória."
            )

        self._validate_optional_datetime(valid_from, "valid_from")
        self._validate_optional_datetime(valid_until, "valid_until")

        if (
            valid_from is not None
            and valid_until is not None
            and valid_until <= valid_from
        ):
            raise ValueError(
                "valid_until precisa ser posterior a valid_from."
            )

        candidate = MemoryCandidate(
            owner_id=owner_id,
            category=category,
            nature=nature,
            sensitivity=sensitivity,
            content=content,
            source_id=source.source_id,
            confidence=confidence,
            valid_until=valid_until,
        )

        evaluation = self.governance.evaluate(candidate)

        if evaluation.decision != PromotionDecision.CONFIRMATION_REQUIRED:
            reasons = " ".join(evaluation.reasons).strip()
            message = "A proposta não foi aceita pela governança."
            if reasons:
                message = f"{message} {reasons}"
            raise ValueError(message)

        memory_id = uuid4()
        version_id = uuid4()

        memory = Memory(
            owner_id=owner_id,
            memory_id=memory_id,
            category=category,
            nature=nature,
            sensitivity=sensitivity,
            status=MemoryStatus.PENDING,
            current_version_id=version_id,
            valid_from=valid_from,
            valid_until=valid_until,
        )

        version = MemoryVersion(
            memory_id=memory_id,
            version_id=version_id,
            version_number=1,
            content=content,
            confidence=confidence,
            source_ids=(source.source_id,),
        )

        self.repository.save_memory(memory, version, [source])

        return MemoryProposalResult(
            memory_id=memory_id,
            version_id=version_id,
        )
