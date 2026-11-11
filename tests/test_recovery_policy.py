import pytest

from elion.core.errors import (
    ProviderError,
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderResponseError,
)
from elion.core.recovery.policy import RecoveryPolicy


@pytest.fixture
def policy():
    return RecoveryPolicy(max_retries=1)


@pytest.mark.parametrize(
    "error",
    [
        ProviderConnectionError("Falha de conexão"),
        ProviderTimeoutError("Tempo excedido"),
    ],
)
def test_erros_transitorios_permitem_retry(policy, error):
    assert policy.should_retry(error, retries_done=0) is True


@pytest.mark.parametrize(
    "error",
    [
        ProviderAuthenticationError("Falha de autenticação"),
        ProviderRateLimitError("Limite atingido"),
        ProviderResponseError("Resposta inválida"),
        ProviderError("Erro genérico"),
        ValueError("Erro inesperado"),
    ],
)
def test_erros_nao_permitem_retry_imediato(policy, error):
    assert policy.should_retry(error, retries_done=0) is False


@pytest.mark.parametrize(
    "error",
    [
        ProviderConnectionError("Falha de conexão"),
        ProviderTimeoutError("Tempo excedido"),
    ],
)
def test_retry_respeita_limite_configurado(policy, error):
    assert policy.should_retry(error, retries_done=0) is True
    assert policy.should_retry(error, retries_done=1) is False


@pytest.mark.parametrize(
    "error",
    [
        ProviderConnectionError("Falha de conexão"),
        ProviderTimeoutError("Tempo excedido"),
        ProviderRateLimitError("Limite atingido"),
    ],
)
def test_erros_recuperaveis_permitem_fallback(policy, error):
    assert policy.should_fallback(error) is True


@pytest.mark.parametrize(
    "error",
    [
        ProviderAuthenticationError("Falha de autenticação"),
        ProviderResponseError("Resposta inválida"),
        ProviderError("Erro genérico"),
        ValueError("Erro inesperado"),
    ],
)
def test_erros_nao_recuperaveis_nao_permitem_fallback(policy, error):
    assert policy.should_fallback(error) is False


def test_limite_de_retry_padrao():
    policy = RecoveryPolicy()

    assert policy.max_retries == 1


def test_limite_de_retry_personalizado():
    policy = RecoveryPolicy(max_retries=3)

    assert policy.max_retries == 3


@pytest.mark.parametrize("value", [-1, 1.5, True, "2", None])
def test_limite_de_retry_invalido(value):
    with pytest.raises((TypeError, ValueError)):
        RecoveryPolicy(max_retries=value)
