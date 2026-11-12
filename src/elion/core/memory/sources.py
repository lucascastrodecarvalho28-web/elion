from dataclasses import dataclass, field
from datetime import datetime

from uuid import UUID, uuid4

from elion.core.memory.enums import SourceType
from elion.core.memory.models import _utc_now


@dataclass(frozen=True)
class MemorySource:
    """Representa a origem de uma informação armazenada."""

    owner_id: UUID
    source_type: SourceType
    source_reference: str

    source_id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=_utc_now)
    description: str | None = None

    def __post_init__(self):
        uuid_fields = {
            "owner_id": self.owner_id,
            "source_id": self.source_id,
        }

        for field_name, value in uuid_fields.items():
            if not isinstance(value, UUID):
                raise TypeError(f"{field_name} precisa ser um UUID.")

        if not isinstance(self.source_type, SourceType):
            raise TypeError("source_type precisa ser SourceType.")

        if (
            not isinstance(self.source_reference, str)
            or not self.source_reference.strip()
        ):
            raise ValueError("source_reference não pode ser vazio.")

        if self.description is not None:
            if not isinstance(self.description, str):
                raise TypeError("description precisa ser uma string.")

            if not self.description.strip():
                raise ValueError("description não pode ser vazia.")

        if not isinstance(self.created_at, datetime):
            raise TypeError("created_at precisa ser um datetime.")

        if (
            self.created_at.tzinfo is None
            or self.created_at.utcoffset() is None
        ):
            raise ValueError("created_at precisa possuir fuso horário.")
