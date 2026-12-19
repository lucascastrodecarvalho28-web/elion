from dataclasses import dataclass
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


class RecoveryExecutor:
    def __init__(
        self,
        policy: RecoveryPolicy | None = None,
        circuit_breakers: dict[str, CircuitBreaker] | None = None,
    ):
        self.policy = policy or RecoveryPolicy()
        self._circuit_breakers = (
            circuit_breakers if circuit_breakers is not None else {}
        )

    def _get_circuit_breaker(self, provider_id: str) -> CircuitBreaker:
        if provider_id not in self._circuit_breakers:
            self._circuit_breakers[provider_id] = CircuitBreaker()

        return self._circuit_breakers[provider_id]

    def execute(
        self,
        providers: Sequence[Any],
        conversation: list[dict[str, str]],
    ) -> RecoveryResult:
        if not providers:
            raise LookupError("Nenhum provider disponível para execução.")

        if not isinstance(conversation, list):
            raise TypeError("conversation precisa ser uma lista.")

        last_error = None
        last_attempted_provider_id = None

        for provider in providers:
            provider_id = getattr(provider, "provider_id", None)

            if not isinstance(provider_id, str) or not provider_id.strip():
                raise ValueError("Provider precisa possuir um provider_id válido.")

            breaker = self._get_circuit_breaker(provider_id)

            if not breaker.allow_request():
                continue

            retries_done = 0

            while True:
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
                    last_error = error
                    breaker.record_failure()

                    if (
                        self.policy.should_retry(error, retries_done)
                        and breaker.allow_request()
                    ):
                        retries_done += 1
                        continue

                    if self.policy.should_fallback(error):
                        break

                    raise

                except ProviderRateLimitError as error:
                    last_error = error
                    breaker.record_neutral_outcome()

                    if self.policy.should_fallback(error):
                        break

                    raise

                except Exception as error:
                    breaker.record_neutral_outcome()
                    error.elion_provider_id = provider_id
                    raise

                breaker.record_success()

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
