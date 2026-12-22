from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import Any, Sequence

from elion.core.errors import (
    ProviderConnectionError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
)
from elion.core.usage.models import TokenUsage
from elion.core.recovery.circuit_breaker import CircuitBreaker
from elion.core.recovery.policy import RecoveryPolicy


@dataclass(frozen=True)
class RecoveryResult:
    response: str
    provider_id: str
    usage: TokenUsage | None = None


class DeadlineCoordinator:
    """Coordena o prazo do turno com a sondagem ativa do circuit breaker."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._expired = False
        self._active_probe = None

    @property
    def expired(self) -> bool:
        with self._lock:
            return self._expired

    def register_probe(self, breaker: CircuitBreaker, generation: int) -> None:
        release = False
        with self._lock:
            if self._expired:
                release = True
            else:
                self._active_probe = (breaker, generation)

        if release:
            breaker.record_neutral_outcome(generation)

    def finish_probe(
        self,
        breaker: CircuitBreaker,
        generation: int,
        record,
        deadline: float | None,
    ) -> bool:
        with self._lock:
            if self._expired or (
                deadline is not None and monotonic() >= deadline
            ):
                return False

            if self._active_probe == (breaker, generation):
                self._active_probe = None
            record()
            return True

    def expire(self) -> None:
        with self._lock:
            self._expired = True
            active_probe = self._active_probe
            self._active_probe = None

        if active_probe is not None:
            breaker, generation = active_probe
            breaker.record_neutral_outcome(generation)


class RecoveryExecutor:
    def __init__(
        self,
        policy: RecoveryPolicy | None = None,
        circuit_breakers: dict[str, CircuitBreaker] | None = None,
    ):
        self.policy = policy or RecoveryPolicy()
        self._circuit_breakers = dict(circuit_breakers or {})
        self._breakers_lock = Lock()

    def _get_circuit_breaker(self, provider_id: str) -> CircuitBreaker:
        with self._breakers_lock:
            breaker = self._circuit_breakers.get(provider_id)
            if breaker is None:
                breaker = CircuitBreaker()
                self._circuit_breakers[provider_id] = breaker
            return breaker

    def _check_deadline(
        self,
        deadline: float | None,
        coordinator: DeadlineCoordinator,
    ) -> None:
        if coordinator.expired or (
            deadline is not None and monotonic() >= deadline
        ):
            coordinator.expire()
            raise ProviderTimeoutError(
                "Tempo limite excedido ao consultar o provedor de IA."
            )

    def execute(
        self,
        providers: Sequence[Any],
        conversation: list[dict[str, str]],
        deadline: float | None = None,
        coordinator: DeadlineCoordinator | None = None,
    ) -> RecoveryResult:
        if not providers:
            raise LookupError("Nenhum provider disponível para execução.")

        if not isinstance(conversation, list):
            raise TypeError("conversation precisa ser uma lista.")

        if coordinator is None:
            coordinator = DeadlineCoordinator()

        last_error = None
        last_attempted_provider_id = None

        for provider in providers:
            provider_id = getattr(provider, "provider_id", None)

            if not isinstance(provider_id, str) or not provider_id.strip():
                raise ValueError("Provider precisa possuir um provider_id válido.")

            self._check_deadline(deadline, coordinator)
            breaker = self._get_circuit_breaker(provider_id)

            generation = breaker.acquire_request()
            if generation is None:
                continue

            coordinator.register_probe(breaker, generation)
            retries_done = 0

            while True:
                self._check_deadline(deadline, coordinator)
                try:
                    last_attempted_provider_id = provider_id
                    attempt = provider.generate_conversation_result(conversation)
                    response = attempt.response

                    if not isinstance(response, str) or not response.strip():
                        error = ProviderResponseError(
                            "O provedor retornou uma resposta inválida."
                        )
                        error.elion_usage = attempt.usage
                        raise error

                except (ProviderConnectionError, ProviderTimeoutError) as error:
                    self._check_deadline(deadline, coordinator)
                    if not coordinator.finish_probe(
                        breaker,
                        generation,
                        lambda: breaker.record_failure(generation),
                        deadline,
                    ):
                        self._check_deadline(deadline, coordinator)
                    last_error = error

                    if self.policy.should_retry(error, retries_done):
                        self._check_deadline(deadline, coordinator)
                        retry_generation = breaker.acquire_request()
                        if retry_generation is not None:
                            coordinator.register_probe(
                                breaker, retry_generation
                            )
                            generation = retry_generation
                            retries_done += 1
                            continue

                    if self.policy.should_fallback(error):
                        break

                    raise

                except ProviderRateLimitError as error:
                    self._check_deadline(deadline, coordinator)
                    if not coordinator.finish_probe(
                        breaker,
                        generation,
                        lambda: breaker.record_neutral_outcome(generation),
                        deadline,
                    ):
                        self._check_deadline(deadline, coordinator)
                    last_error = error

                    if self.policy.should_fallback(error):
                        break

                    raise

                except Exception as error:
                    self._check_deadline(deadline, coordinator)
                    if not coordinator.finish_probe(
                        breaker,
                        generation,
                        lambda: breaker.record_neutral_outcome(generation),
                        deadline,
                    ):
                        self._check_deadline(deadline, coordinator)
                    error.elion_provider_id = provider_id
                    raise

                self._check_deadline(deadline, coordinator)
                if not coordinator.finish_probe(
                    breaker,
                    generation,
                    lambda: breaker.record_success(generation),
                    deadline,
                ):
                    self._check_deadline(deadline, coordinator)

                return RecoveryResult(
                    response=response,
                    provider_id=provider_id,
                    usage=attempt.usage,
                )

        if last_error is not None:
            last_error.elion_provider_id = last_attempted_provider_id
            raise last_error

        raise LookupError(
            "Nenhum provider disponível: todos os circuit breakers estão abertos."
        )
