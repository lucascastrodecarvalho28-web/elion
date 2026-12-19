from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import MagicMock

import pytest

from elion.core.providers.availability import (
    AvailabilityRegistry,
    AvailabilityStatus,
)


def test_registra_e_consulta_disponibilidade():
    registry = AvailabilityRegistry()

    registry.set_status("deepseek:deepseek-v4-pro", AvailabilityStatus.AVAILABLE)

    assert registry.get_status(
        "deepseek:deepseek-v4-pro"
    ) is AvailabilityStatus.AVAILABLE


def test_provider_nao_cadastrado_tem_estado_desconhecido():
    registry = AvailabilityRegistry()

    assert registry.get_status(
        "unknown:model"
    ) is AvailabilityStatus.UNKNOWN


def test_permite_atualizar_disponibilidade():
    registry = AvailabilityRegistry()

    registry.set_status("deepseek:model", AvailabilityStatus.AVAILABLE)
    registry.set_status("deepseek:model", AvailabilityStatus.UNAVAILABLE)

    assert registry.get_status(
        "deepseek:model"
    ) is AvailabilityStatus.UNAVAILABLE


def test_rejeita_identificador_vazio():
    registry = AvailabilityRegistry()

    with pytest.raises(ValueError):
        registry.set_status("", AvailabilityStatus.AVAILABLE)


def test_rejeita_estado_invalido():
    registry = AvailabilityRegistry()

    with pytest.raises(TypeError):
        registry.set_status("deepseek:model", "disponível")


def test_rejeita_identificador_invalido_na_consulta():
    registry = AvailabilityRegistry()

    with pytest.raises(ValueError):
        registry.get_status(" ")


def test_leitura_aguarda_publicacao_do_status_concorrente():
    registry = AvailabilityRegistry()
    writing, release_write, reader_waiting = Event(), Event(), Event()
    lock = registry._lock

    def acquire():
        if not lock.acquire(blocking=False):
            reader_waiting.set()
            lock.acquire()

    observed_lock = MagicMock()
    observed_lock.__enter__.side_effect = acquire
    observed_lock.__exit__.side_effect = lambda *_: lock.release()
    registry._lock = observed_lock

    class BlockingStatuses(dict):
        def __setitem__(self, key, value):
            writing.set()
            assert release_write.wait(timeout=5)
            super().__setitem__(key, value)

    provider_id = "deepseek:model"
    registry._statuses = BlockingStatuses({provider_id: AvailabilityStatus.AVAILABLE})
    with ThreadPoolExecutor(max_workers=2) as pool:
        writer = pool.submit(
            registry.set_status, provider_id, AvailabilityStatus.UNAVAILABLE
        )
        try:
            assert writing.wait(timeout=5)
            reader = pool.submit(registry.get_status, provider_id)
            assert reader_waiting.wait(timeout=5)
        finally:
            release_write.set()
        writer.result(timeout=5)
        assert reader.result(timeout=5) is AvailabilityStatus.UNAVAILABLE
