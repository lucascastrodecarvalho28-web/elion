from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from elion.core.memory.enums import (
    AuthorizationOperation,
    AuthorizationStatus,
)
from elion.core.memory.models import _utc_now


@dataclass(frozen=True)
class MemoryAuthorization:
    """Representa uma autorização vinculada a um recurso e operação."""

    owner_id: UUID
    resource_id: UUID
    operation: AuthorizationOperation

    authorization_id: UUID = field(default_factory=uuid4)
    status: AuthorizationStatus = AuthorizationStatus.PENDING
    confirmation_reference: str | None = None
    target_version_id: UUID | None = None
    created_at: datetime = field(default_factory=_utc_now)
    granted_at: datetime | None = None
    denied_at: datetime | None = None
    revoked_at: datetime | None = None
    expires_at: datetime | None = None

    def __post_init__(self):
        uuid_fields = {
            "owner_id": self.owner_id,
            "resource_id": self.resource_id,
            "authorization_id": self.authorization_id,
        }

        for field_name, value in uuid_fields.items():
            if not isinstance(value, UUID):
                raise TypeError(f"{field_name} precisa ser um UUID.")

        if self.target_version_id is not None and not isinstance(
            self.target_version_id, UUID
        ):
            raise TypeError("target_version_id precisa ser um UUID.")

        if not isinstance(self.operation, AuthorizationOperation):
            raise TypeError(
                "operation precisa ser AuthorizationOperation."
            )

        if not isinstance(self.status, AuthorizationStatus):
            raise TypeError(
                "status precisa ser AuthorizationStatus."
            )

        if self.confirmation_reference is not None:
            if (
                not isinstance(self.confirmation_reference, str)
                or not self.confirmation_reference.strip()
            ):
                raise ValueError(
                    "confirmation_reference não pode ser vazia."
                )

        if not isinstance(self.created_at, datetime):
            raise TypeError("created_at precisa ser um datetime.")

        datetime_fields = {
            "created_at": self.created_at,
            "granted_at": self.granted_at,
            "denied_at": self.denied_at,
            "revoked_at": self.revoked_at,
            "expires_at": self.expires_at,
        }

        for field_name, value in datetime_fields.items():
            if value is None:
                continue

            if not isinstance(value, datetime):
                raise TypeError(
                    f"{field_name} precisa ser um datetime."
                )

            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(
                    f"{field_name} precisa possuir fuso horário."
                )

        if self.created_at is not None:
            for field_name in (
                "granted_at",
                "denied_at",
                "revoked_at",
            ):
                value = getattr(self, field_name)
                if value is not None and value < self.created_at:
                    raise ValueError(
                        f"{field_name} não pode ser anterior a created_at."
                    )

        if (
            self.expires_at is not None
            and self.expires_at <= self.created_at
        ):
            raise ValueError(
                "expires_at precisa ser posterior a created_at."
            )

        if (
            self.granted_at is not None
            and self.expires_at is not None
            and self.expires_at <= self.granted_at
        ):
            raise ValueError(
                "expires_at precisa ser posterior a granted_at."
            )

        if self.status == AuthorizationStatus.PENDING:
            if any((
                self.granted_at,
                self.denied_at,
                self.revoked_at,
            )):
                raise ValueError(
                    "Uma autorização pendente não pode possuir decisão registrada."
                )
            if self.confirmation_reference is not None:
                raise ValueError(
                    "Uma autorização pendente não pode possuir referência de confirmação."
                )


        elif self.status == AuthorizationStatus.GRANTED:
            if self.granted_at is None:
                raise ValueError(
                    "Uma autorização concedida precisa de granted_at."
                )

            if not self.confirmation_reference:
                raise ValueError(
                    "Uma autorização concedida precisa de evidência de consentimento."
                )

            if self.denied_at is not None or self.revoked_at is not None:
                raise ValueError(
                    "Uma autorização concedida não pode possuir negação ou revogação."
                )

        elif self.status == AuthorizationStatus.DENIED:
            if self.denied_at is None:
                raise ValueError(
                    "Uma autorização negada precisa de denied_at."
                )

            if self.granted_at is not None or self.revoked_at is not None:
                raise ValueError(
                    "Uma autorização negada não pode possuir concessão ou revogação."
                )

        elif self.status == AuthorizationStatus.REVOKED:
            if self.granted_at is None or self.revoked_at is None:
                raise ValueError(
                    "Uma autorização revogada precisa de concessão e revogação."
                )

            if self.confirmation_reference is None:
                raise ValueError(
                    "Uma autorização revogada precisa preservar a evidência original."
                )

            if self.denied_at is not None:
                raise ValueError(
                    "Uma autorização revogada não pode possuir denied_at."
                )

            if self.revoked_at < self.granted_at:
                raise ValueError(
                    "revoked_at não pode ser anterior a granted_at."
                )

        elif self.status == AuthorizationStatus.EXPIRED:
            if self.expires_at is None:
                raise ValueError(
                    "Uma autorização expirada precisa de expires_at."
                )

            if self.denied_at is not None or self.revoked_at is not None:
                raise ValueError(
                    "Uma autorização expirada não pode possuir negação ou revogação."
                )

            if (
                self.granted_at is not None
                and not self.confirmation_reference
            ):
                raise ValueError(
                    "Uma autorização expirada após concessão precisa preservar a evidência de consentimento."
                )
