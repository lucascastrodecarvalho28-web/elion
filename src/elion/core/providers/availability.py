from enum import Enum
from threading import Lock


class AvailabilityStatus(Enum):
    """Estados conhecidos de disponibilidade de um provider."""

    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


class AvailabilityRegistry:
    """Armazena e consulta a disponibilidade dos providers."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._statuses: dict[str, AvailabilityStatus] = {}

    @staticmethod
    def _validate_provider_id(provider_id: str) -> None:
        if not isinstance(provider_id, str):
            raise TypeError("provider_id precisa ser um texto.")

        if not provider_id.strip():
            raise ValueError("provider_id não pode ser vazio.")

    def set_status(
        self,
        provider_id: str,
        status: AvailabilityStatus,
    ) -> None:
        """Registra ou atualiza a disponibilidade de um provider."""

        self._validate_provider_id(provider_id)

        if not isinstance(status, AvailabilityStatus):
            raise TypeError("status precisa ser um AvailabilityStatus.")

        with self._lock:
            self._statuses[provider_id.strip()] = status

    def get_status(self, provider_id: str) -> AvailabilityStatus:
        """Consulta a disponibilidade. Ausência significa UNKNOWN."""

        self._validate_provider_id(provider_id)

        with self._lock:
            return self._statuses.get(
                provider_id.strip(),
                AvailabilityStatus.UNKNOWN,
            )
