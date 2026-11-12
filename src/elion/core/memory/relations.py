from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from elion.core.memory.enums import MemoryRelationType
from elion.core.memory.models import _utc_now


@dataclass(frozen=True)
class MemoryRelation:
    """Representa uma relação entre duas memórias do mesmo usuário."""

    owner_id: UUID
    source_memory_id: UUID
    target_memory_id: UUID
    relation_type: MemoryRelationType

    relation_id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=_utc_now)

    def __post_init__(self):
        uuid_fields = {
            "owner_id": self.owner_id,
            "source_memory_id": self.source_memory_id,
            "target_memory_id": self.target_memory_id,
            "relation_id": self.relation_id,
        }

        for field_name, value in uuid_fields.items():
            if not isinstance(value, UUID):
                raise TypeError(f"{field_name} precisa ser um UUID.")

        if self.source_memory_id == self.target_memory_id:
            raise ValueError(
                "Uma memória não pode estabelecer relação consigo mesma."
            )

        if not isinstance(self.relation_type, MemoryRelationType):
            raise TypeError(
                "relation_type precisa ser MemoryRelationType."
            )

        if not isinstance(self.created_at, datetime):
            raise TypeError("created_at precisa ser um datetime.")

        if (
            self.created_at.tzinfo is None
            or self.created_at.utcoffset() is None
        ):
            raise ValueError(
                "created_at precisa possuir fuso horário."
            )
