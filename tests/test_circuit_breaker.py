import pytest

from elion.core.recovery.circuit_breaker import (
    CircuitBreaker,
    CircuitState,
)


@pytest.fixture
def clock(monkeypatch):
    current = [100.0]

    monkeypatch.setattr(
        "elion.core.recovery.circuit_breaker.monotonic",
        lambda: current[0],
    )

    return current


def test_inicia_fechado():
    breaker = CircuitBreaker()

    assert breaker.state is CircuitState.CLOSED
    assert breaker.allow_request() is True


def test_abre_apos_limite_de_falhas():
    breaker = CircuitBreaker(failure_threshold=2)

    breaker.record_failure()
    assert breaker.state is CircuitState.CLOSED

    breaker.record_failure()
    assert breaker.state is CircuitState.OPEN


def test_circuito_aberto_bloqueia_chamadas():
    breaker = CircuitBreaker(failure_threshold=1)

    breaker.record_failure()

    assert breaker.allow_request() is False


def test_circuito_passa_para_half_open_apos_timeout(clock):
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=30,
    )

    breaker.record_failure()

    clock[0] += 30

    assert breaker.allow_request() is True
    assert breaker.state is CircuitState.HALF_OPEN


def test_sucesso_fecha_circuito(clock):
    breaker = CircuitBreaker(failure_threshold=1)

    breaker.record_failure()
    clock[0] += 30

    assert breaker.allow_request() is True

    breaker.record_success()

    assert breaker.state is CircuitState.CLOSED


def test_falha_em_half_open_reabre_circuito(clock):
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=30,
    )

    breaker.record_failure()
    clock[0] += 30

    assert breaker.allow_request() is True

    breaker.record_failure()

    assert breaker.state is CircuitState.OPEN
    assert breaker.allow_request() is False


def test_nao_permite_dois_testes_simultaneos_em_half_open(clock):
    breaker = CircuitBreaker(failure_threshold=1)

    breaker.record_failure()
    clock[0] += 30

    assert breaker.allow_request() is True
    assert breaker.allow_request() is False


@pytest.mark.parametrize(
    "kwargs",
    [
        {"failure_threshold": 0},
        {"failure_threshold": -1},
        {"recovery_timeout": 0},
        {"recovery_timeout": -1},
        {"failure_threshold": True},
        {"recovery_timeout": True},
    ],
)
def test_rejeita_configuracao_invalida(kwargs):
    with pytest.raises((TypeError, ValueError)):
        CircuitBreaker(**kwargs)
