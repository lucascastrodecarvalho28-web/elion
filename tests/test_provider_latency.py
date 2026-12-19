from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import MagicMock

import pytest

from elion.core.providers.latency import LatencyRegistry


def test_registra_e_consulta_latencia():
    registry = LatencyRegistry()

    registry.record("deepseek:model", 250.0)

    assert registry.get_average("deepseek:model") == 250.0


def test_calcula_media_de_latencia():
    registry = LatencyRegistry()

    registry.record("deepseek:model", 200.0)
    registry.record("deepseek:model", 400.0)

    assert registry.get_average("deepseek:model") == 300.0


def test_consulta_quantidade_de_medicoes():
    registry = LatencyRegistry()

    registry.record("deepseek:model", 200.0)
    registry.record("deepseek:model", 300.0)
    registry.record("deepseek:model", 400.0)

    assert registry.get_count("deepseek:model") == 3


def test_consulta_ultima_medicao():
    registry = LatencyRegistry()

    registry.record("deepseek:model", 200.0)
    registry.record("deepseek:model", 350.0)

    assert registry.get_last("deepseek:model") == 350.0


def test_provider_sem_medicoes_tem_latencia_desconhecida():
    registry = LatencyRegistry()

    assert registry.get_average("unknown:model") is None


def test_rejeita_identificador_vazio():
    registry = LatencyRegistry()

    with pytest.raises(ValueError):
        registry.record(" ", 200.0)


@pytest.mark.parametrize("latency", [-1, float("inf"), float("nan")])
def test_rejeita_latencia_invalida(latency):
    registry = LatencyRegistry()

    with pytest.raises(ValueError):
        registry.record("deepseek:model", latency)


def test_rejeita_latencia_que_nao_seja_numerica():
    registry = LatencyRegistry()

    with pytest.raises(TypeError):
        registry.record("deepseek:model", "rápido")


def test_rejeita_identificador_invalido_na_consulta():
    registry = LatencyRegistry()

    with pytest.raises(ValueError):
        registry.get_average("")


def test_media_nao_mistura_soma_e_contagem_de_medicoes_concorrentes():
    registry = LatencyRegistry()
    provider_id = "deepseek:model"
    summing, release_sum, writer_waiting = Event(), Event(), Event()
    lock = registry._lock

    def acquire():
        if not lock.acquire(blocking=False):
            writer_waiting.set()
            lock.acquire()

    observed_lock = MagicMock()
    observed_lock.__enter__.side_effect = acquire
    observed_lock.__exit__.side_effect = lambda *_: lock.release()
    registry._lock = observed_lock

    class BlockingMeasurements(list):
        def __iter__(self):
            snapshot = tuple(super().__iter__())
            summing.set()
            assert release_sum.wait(timeout=5)
            return iter(snapshot)

    registry._measurements[provider_id] = BlockingMeasurements([200.0])
    with ThreadPoolExecutor(max_workers=2) as pool:
        reader = pool.submit(registry.get_average, provider_id)
        try:
            assert summing.wait(timeout=5)
            writer = pool.submit(registry.record, provider_id, 400.0)
            assert writer_waiting.wait(timeout=5)
        finally:
            release_sum.set()
        assert reader.result(timeout=5) == 200.0
        writer.result(timeout=5)

    assert registry.get_average(provider_id) == 300.0
    assert registry.get_count(provider_id) == 2
    assert registry.get_last(provider_id) == 400.0
