from enum import Enum
from math import isfinite
from threading import Lock
from time import monotonic


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Protege um provider contra chamadas repetidas durante falhas."""

    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_timeout: float = 30.0,
    ) -> None:
        if isinstance(failure_threshold, bool) or not isinstance(
            failure_threshold, int
        ):
            raise TypeError("failure_threshold precisa ser um inteiro.")

        if failure_threshold <= 0:
            raise ValueError("failure_threshold precisa ser maior que zero.")

        if isinstance(recovery_timeout, bool) or not isinstance(
            recovery_timeout, (int, float)
        ):
            raise TypeError("recovery_timeout precisa ser numérico.")

        if not isfinite(recovery_timeout) or recovery_timeout <= 0:
            raise ValueError("recovery_timeout precisa ser positivo e finito.")

        self.failure_threshold = failure_threshold
        self.recovery_timeout = float(recovery_timeout)

        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.opened_at = None
        self._generation = 0
        self._lock = Lock()

    def allow_request(self) -> bool:
        """Verifica e reserva uma autorização no formato booleano."""
        return self.acquire_request() is not None

    def acquire_request(self) -> int | None:
        """Autoriza uma tentativa e retorna a geração que deve receber seu resultado."""
        with self._lock:
            if self.state is CircuitState.CLOSED:
                return self._generation

            if self.state is CircuitState.OPEN:
                elapsed = monotonic() - self.opened_at
                if elapsed >= self.recovery_timeout:
                    self.state = CircuitState.HALF_OPEN
                    return self._generation

            # Em HALF_OPEN, a tentativa que fez a transição é a única sondagem.
            return None

    def record_success(self, generation: int | None = None) -> None:
        """Registra sucesso e fecha o circuito se a tentativa ainda for atual."""
        with self._lock:
            if generation is not None and generation != self._generation:
                return
            if self.state is not CircuitState.CLOSED:
                self._generation += 1
            self.state = CircuitState.CLOSED
            self.failure_count = 0
            self.opened_at = None

    def record_neutral_outcome(self, generation: int | None = None) -> None:
        """Reabre o circuito após sondagem neutra sem contar uma falha."""
        with self._lock:
            if generation is not None and generation != self._generation:
                return
            if self.state is CircuitState.HALF_OPEN:
                self._open()

    def record_failure(self, generation: int | None = None) -> None:
        """Conta uma falha se a tentativa ainda pertencer à geração atual."""
        with self._lock:
            if generation is not None and generation != self._generation:
                return
            self.failure_count += 1
            if (
                self.state is CircuitState.HALF_OPEN
                or self.failure_count >= self.failure_threshold
            ):
                self._open()

    def _open(self) -> None:
        # Chamado com o lock adquirido. Invalida autorizações anteriores.
        self._generation += 1
        self.state = CircuitState.OPEN
        self.opened_at = monotonic()
