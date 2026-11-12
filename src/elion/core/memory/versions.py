from dataclasses import dataclass, field
from datetime import datetime
from math import isfinite
from uuid import UUID, uuid4

from elion.core.memory.models import _utc_now


@dataclass(frozen=True)
class MemoryVersion:
    """Representa uma versão imutável do conteúdo de uma memória."""

    memory_id: UUID
    version_number: int
    content: str
    confidence: float

    version_id: UUID = field(default_factory=uuid4)
    source_ids: tuple[UUID, ...] = field(default_factory=tuple)
    previous_version_id: UUID | None = None
    created_at: datetime = field(default_factory=_utc_now)

    def __post_init__(self):
        uuid_fields = {
            "memory_id": self.memory_id,
            "version_id": self.version_id,
            "previous_version_id": self.previous_version_id,
        }

        for field_name, value in uuid_fields.items():
            if value is not None and not isinstance(value, UUID):
                raise TypeError(f"{field_name} precisa ser um UUID.")

        if (
            isinstance(self.version_number, bool)
            or not isinstance(self.version_number, int)
        ):
            raise TypeError("version_number precisa ser um inteiro.")

        if self.version_number < 1:
            raise ValueError("version_number precisa ser positivo.")

        if not isinstance(self.content, str) or not self.content.strip():
            raise ValueError("O conteúdo da versão não pode ser vazio.")

        if (
            isinstance(self.confidence, bool)
            or not isinstance(self.confidence, (int, float))
        ):
            raise TypeError("confidence precisa ser numérico.")

        confidence = float(self.confidence)
        if not isfinite(confidence) or not 0 <= confidence <= 1:
            raise ValueError(
                "confidence precisa ser finito e estar entre 0 e 1."
            )
        object.__setattr__(self, "confidence", confidence)

        if isinstance(self.source_ids, (list, tuple)):
            source_ids = tuple(self.source_ids)
            object.__setattr__(self, "source_ids", source_ids)
        else:
            raise TypeError("source_ids precisa ser uma lista ou tupla.")

        if any(not isinstance(source_id, UUID) for source_id in self.source_ids):
            raise TypeError("Todos os source_ids precisam ser UUID.")

        if len(set(self.source_ids)) != len(self.source_ids):
            raise ValueError("source_ids não pode conter identificadores repetidos.")

        if not isinstance(self.created_at, datetime):
            raise TypeError("created_at precisa ser um datetime.")

        if self.created_at.tzinfo is None or self.created_at.utcoffset() is None:
            raise ValueError("created_at precisa possuir fuso horário.")

        if (
            self.previous_version_id is not None
            and self.previous_version_id == self.version_id
        ):
            raise ValueError("Uma versão não pode ser anterior a ela mesma.")
