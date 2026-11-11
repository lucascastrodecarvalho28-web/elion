from elion.core.errors import (
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
)


class RecoveryPolicy:
    """Define quais falhas permitem retry ou fallback."""

    def __init__(self, max_retries: int = 1) -> None:
        if isinstance(max_retries, bool) or not isinstance(max_retries, int):
            raise TypeError("max_retries precisa ser um número inteiro.")

        if max_retries < 0:
            raise ValueError("max_retries não pode ser negativo.")

        self.max_retries = max_retries

    def should_retry(
        self,
        error: Exception,
        retries_done: int = 0,
    ) -> bool:
        """Permite repetir apenas falhas transitórias de conexão e timeout."""

        if isinstance(retries_done, bool) or not isinstance(retries_done, int):
            raise TypeError("retries_done precisa ser um número inteiro.")

        if retries_done < 0:
            raise ValueError("retries_done não pode ser negativo.")

        if retries_done >= self.max_retries:
            return False

        return isinstance(
            error,
            (ProviderConnectionError, ProviderTimeoutError),
        )

    def should_fallback(self, error: Exception) -> bool:
        """Identifica falhas que permitem tentar outro provider."""

        return isinstance(
            error,
            (
                ProviderConnectionError,
                ProviderTimeoutError,
                ProviderRateLimitError,
            ),
        )
