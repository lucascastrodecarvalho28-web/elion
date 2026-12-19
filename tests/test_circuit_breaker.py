import pytest
from threading import Barrier, Thread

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


def test_apenas_uma_thread_recebe_autorizacao_em_half_open(clock):
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=30,
    )

    breaker.record_failure()
    clock[0] += 30

    total_threads = 20
    barrier = Barrier(total_threads)
    results = []

    def tentar_acesso():
        barrier.wait()
        results.append(breaker.allow_request())

    threads = [
        Thread(target=tentar_acesso)
        for _ in range(total_threads)
    ]

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join()

    assert results.count(True) == 1
    assert results.count(False) == total_threads - 1
    assert breaker.state is CircuitState.HALF_OPEN


@pytest.mark.parametrize(
    "record", ["record_success", "record_failure", "record_neutral_outcome"]
)
def test_resultado_antigo_nao_altera_abertura_ou_recuperacao(clock, record):
    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=30)
    old_request = breaker.acquire_request()
    assert old_request is not None
    breaker.record_failure(old_request)
    opened_at = breaker.opened_at

    clock[0] += 10
    getattr(breaker, record)(old_request)
    assert breaker.state is CircuitState.OPEN
    assert breaker.opened_at == opened_at
    assert breaker.failure_count == 1
    assert breaker.acquire_request() is None

    clock[0] += 20
    probe = breaker.acquire_request()
    assert probe is not None
    breaker.record_success(probe)
    getattr(breaker, record)(old_request)
    assert breaker.state is CircuitState.CLOSED
    assert breaker.failure_count == 0
    assert breaker.opened_at is None
