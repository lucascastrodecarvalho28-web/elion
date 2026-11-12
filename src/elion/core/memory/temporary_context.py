from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from elion.core.memory.enums import InformationNature, SensitivityLevel
from elion.core.memory.models import _utc_now


@dataclass(frozen=True)
class TemporaryMemoryContext:
    """Representa uma informação disponível apenas para contexto temporário."""

    owner_id: UUID
    content: str
    nature: InformationNature
    sensitivity: SensitivityLevel
    source_id: UUID
    purpose: str
    expires_at: datetime

    context_id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=_utc_now)

    def __post_init__(self):
        uuid_fields = {
            "owner_id": self.owner_id,
            "source_id": self.source_id,
            "context_id": self.context_id,
        }

        for field_name, value in uuid_fields.items():
            if not isinstance(value, UUID):
                raise TypeError(f"{field_name} precisa ser um UUID.")

        if not isinstance(self.nature, InformationNature):
            raise TypeError("nature precisa ser InformationNature.")

        if not isinstance(self.sensitivity, SensitivityLevel):
            raise TypeError("sensitivity precisa ser SensitivityLevel.")

        if not isinstance(self.content, str) or not self.content.strip():
            raise ValueError("O conteúdo temporário não pode ser vazio.")

        if not isinstance(self.purpose, str) or not self.purpose.strip():
            raise ValueError("purpose não pode ser vazio.")

        if self.sensitivity == SensitivityLevel.CREDENTIALS:
            raise ValueError(
                "Credenciais não podem ser armazenadas em contexto de memória."
            )

        for field_name, value in (
            ("created_at", self.created_at),
            ("expires_at", self.expires_at),
        ):
            if not isinstance(value, datetime):
                raise TypeError(f"{field_name} precisa ser um datetime.")

            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(
                    f"{field_name} precisa possuir fuso horário."
                )

        if self.expires_at <= self.created_at:
            raise ValueError(
                "expires_at precisa ser posterior a created_at."
            )
