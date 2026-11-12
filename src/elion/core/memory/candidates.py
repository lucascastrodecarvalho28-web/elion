from dataclasses import dataclass, field
from datetime import datetime
from math import isfinite
from uuid import UUID, uuid4

from elion.core.memory.enums import (
    CandidateDisposition,
    InformationNature,
    MemoryCategory,
    PromotionDecision,
    SensitivityLevel,
)
from elion.core.memory.models import _utc_now


@dataclass(frozen=True)
class MemoryCandidate:
    """Representa uma informação extraída ainda não consolidada como memória."""

    owner_id: UUID
    category: MemoryCategory
    nature: InformationNature
    sensitivity: SensitivityLevel
    content: str
    source_id: UUID
    confidence: float

    candidate_id: UUID = field(default_factory=uuid4)
    disposition: CandidateDisposition = CandidateDisposition.CANDIDATE
    promotion_decision: PromotionDecision = PromotionDecision.CONFIRMATION_REQUIRED
    related_memory_ids: tuple[UUID, ...] = field(default_factory=tuple)
    extracted_at: datetime = field(default_factory=_utc_now)
    valid_until: datetime | None = None

    def __post_init__(self):
        uuid_fields = {
            "owner_id": self.owner_id,
            "source_id": self.source_id,
            "candidate_id": self.candidate_id,
        }

        for field_name, value in uuid_fields.items():
            if not isinstance(value, UUID):
                raise TypeError(f"{field_name} precisa ser um UUID.")

        enum_fields = {
            "category": (self.category, MemoryCategory),
            "nature": (self.nature, InformationNature),
            "sensitivity": (self.sensitivity, SensitivityLevel),
            "disposition": (self.disposition, CandidateDisposition),
            "promotion_decision": (
                self.promotion_decision,
                PromotionDecision,
            ),
        }

        for field_name, (value, expected_type) in enum_fields.items():
            if not isinstance(value, expected_type):
                raise TypeError(
                    f"{field_name} precisa ser {expected_type.__name__}."
                )

        if not isinstance(self.content, str) or not self.content.strip():
            raise ValueError("O conteúdo do candidato não pode ser vazio.")

        if (
            isinstance(self.confidence, bool)
            or not isinstance(self.confidence, (int, float))
        ):
            raise TypeError("confidence precisa ser numérico.")

        confidence = float(self.confidence)
        if not isfinite(confidence) or not 0 <= confidence <= 1:
            raise ValueError("confidence precisa ser finito e estar entre 0 e 1.")
        object.__setattr__(self, "confidence", confidence)

        if self.sensitivity == SensitivityLevel.CREDENTIALS:
            raise ValueError(
                "Credenciais não podem ser armazenadas como candidatos de memória."
            )

        if (
            self.nature == InformationNature.INFERRED
            and self.promotion_decision == PromotionDecision.AUTOMATIC_APPROVED
        ):
            raise ValueError(
                "Informações inferidas não podem receber aprovação automática."
            )

        if (
            self.sensitivity == SensitivityLevel.SENSITIVE
            and self.promotion_decision == PromotionDecision.AUTOMATIC_APPROVED
        ):
            raise ValueError(
                "Informações sensíveis exigem confirmação explícita."
            )

        if isinstance(self.related_memory_ids, (list, tuple)):
            related_ids = tuple(self.related_memory_ids)
            object.__setattr__(self, "related_memory_ids", related_ids)
        else:
            raise TypeError(
                "related_memory_ids precisa ser uma lista ou tupla."
            )

        if any(
            not isinstance(memory_id, UUID)
            for memory_id in self.related_memory_ids
        ):
            raise TypeError("Todos os related_memory_ids precisam ser UUID.")

        if len(set(self.related_memory_ids)) != len(self.related_memory_ids):
            raise ValueError(
                "related_memory_ids não pode conter identificadores repetidos."
            )

        if not isinstance(self.extracted_at, datetime):
            raise TypeError("extracted_at precisa ser um datetime.")

        for field_name, value in (
            ("extracted_at", self.extracted_at),
            ("valid_until", self.valid_until),
        ):
            if value is not None:
                if not isinstance(value, datetime):
                    raise TypeError(f"{field_name} precisa ser um datetime.")

                if value.tzinfo is None or value.utcoffset() is None:
                    raise ValueError(
                        f"{field_name} precisa possuir fuso horário."
                    )

        if (
            self.valid_until is not None
            and self.valid_until <= self.extracted_at
        ):
            raise ValueError(
                "valid_until precisa ser posterior a extracted_at."
            )
