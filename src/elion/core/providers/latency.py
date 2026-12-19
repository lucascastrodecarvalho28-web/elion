from math import isfinite
from threading import Lock


class LatencyRegistry:
    """Armazena e consulta medições de latência dos providers."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._measurements: dict[str, list[float]] = {}

    @staticmethod
    def _validate_provider_id(provider_id: str) -> None:
        if not isinstance(provider_id, str):
            raise TypeError("provider_id precisa ser um texto.")

        if not provider_id.strip():
            raise ValueError("provider_id não pode ser vazio.")

    @staticmethod
    def _validate_latency(latency_ms: float) -> None:
        if isinstance(latency_ms, bool) or not isinstance(
            latency_ms, (int, float)
        ):
            raise TypeError("A latência precisa ser numérica.")

        if not isfinite(latency_ms) or latency_ms < 0:
            raise ValueError(
                "A latência precisa ser finita e não negativa."
            )

    def record(self, provider_id: str, latency_ms: float) -> None:
        """Registra uma nova medição em milissegundos."""

        self._validate_provider_id(provider_id)
        self._validate_latency(latency_ms)

        with self._lock:
            self._measurements.setdefault(
                provider_id.strip(), []
            ).append(float(latency_ms))

    def get_average(self, provider_id: str) -> float | None:
        """Retorna a média ou None quando não existem medições."""

        self._validate_provider_id(provider_id)

        with self._lock:
            measurements = self._measurements.get(provider_id.strip())

            if not measurements:
                return None

            return sum(measurements) / len(measurements)

    def get_count(self, provider_id: str) -> int:
        """Retorna a quantidade de medições registradas."""

        self._validate_provider_id(provider_id)

        with self._lock:
            return len(self._measurements.get(provider_id.strip(), []))

    def get_last(self, provider_id: str) -> float | None:
        """Retorna a última medição ou None."""

        self._validate_provider_id(provider_id)

        with self._lock:
            measurements = self._measurements.get(provider_id.strip())

            if not measurements:
                return None

            return measurements[-1]
