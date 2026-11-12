from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID, uuid4

from elion.core.memory.enums import (
    InformationNature,
    MemoryCategory,
    MemoryStatus,
    SensitivityLevel,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Memory:
    """Representa uma memória pertencente a um usuário."""

    owner_id: UUID
    category: MemoryCategory
    nature: InformationNature
    sensitivity: SensitivityLevel
    current_version_id: UUID

    memory_id: UUID = field(default_factory=uuid4)
    status: MemoryStatus = MemoryStatus.PENDING
    created_at: datetime = field(default_factory=_utc_now)
    updated_at: datetime = field(default_factory=_utc_now)
    valid_from: datetime | None = None
    valid_until: datetime | None = None

    def __post_init__(self):
        uuid_fields = {
            "owner_id": self.owner_id,
            "memory_id": self.memory_id,
            "current_version_id": self.current_version_id,
        }

        for field_name, value in uuid_fields.items():
            if not isinstance(value, UUID):
                raise TypeError(f"{field_name} precisa ser um UUID.")

        enum_fields = {
            "category": (self.category, MemoryCategory),
            "nature": (self.nature, InformationNature),
            "sensitivity": (self.sensitivity, SensitivityLevel),
            "status": (self.status, MemoryStatus),
        }

        for field_name, (value, expected_type) in enum_fields.items():
            if not isinstance(value, expected_type):
                raise TypeError(
                    f"{field_name} precisa ser {expected_type.__name__}."
                )

        datetime_fields = {
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "valid_from": self.valid_from,
            "valid_until": self.valid_until,
        }

        for field_name, value in datetime_fields.items():
            if value is None:
                continue

            if not isinstance(value, datetime):
                raise TypeError(f"{field_name} precisa ser um datetime.")

            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(
                    f"{field_name} precisa possuir fuso horário."
                )

        if self.updated_at < self.created_at:
            raise ValueError(
                "updated_at não pode ser anterior a created_at."
            )

        if (
            self.valid_from is not None
            and self.valid_until is not None
            and self.valid_until <= self.valid_from
        ):
            raise ValueError(
                "valid_until precisa ser posterior a valid_from."
            )
