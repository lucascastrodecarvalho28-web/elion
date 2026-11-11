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
        self._half_open_trial = False
        self._lock = Lock()

    def allow_request(self) -> bool:
        """Verifica atomicamente se uma chamada pode ser realizada."""

        with self._lock:
            if self.state is CircuitState.CLOSED:
                return True

            if self.state is CircuitState.OPEN:
                elapsed = monotonic() - self.opened_at

                if elapsed < self.recovery_timeout:
                    return False

                self.state = CircuitState.HALF_OPEN
                self._half_open_trial = False

            if self.state is CircuitState.HALF_OPEN:
                if self._half_open_trial:
                    return False

                self._half_open_trial = True
                return True

            return False

    def record_success(self) -> None:
        """Registra sucesso e fecha o circuito."""

        with self._lock:
            self.state = CircuitState.CLOSED
            self.failure_count = 0
            self.opened_at = None
            self._half_open_trial = False

    def record_neutral_outcome(self) -> None:
        """Libera uma tentativa HALF_OPEN sem contabilizar indisponibilidade.

        O circuito volta para OPEN e inicia um novo período de recuperação.
        Em CLOSED, não altera o estado nem o contador de falhas.
        """

        with self._lock:
            if self.state is CircuitState.HALF_OPEN:
                self.state = CircuitState.OPEN
                self.opened_at = monotonic()
                self._half_open_trial = False

    def record_failure(self) -> None:
        """Registra falha e abre ou mantém aberto o circuito."""

        with self._lock:
            self.failure_count += 1

            if (
                self.state is CircuitState.HALF_OPEN
                or self.failure_count >= self.failure_threshold
            ):
                self.state = CircuitState.OPEN
                self.opened_at = monotonic()
                self._half_open_trial = False
