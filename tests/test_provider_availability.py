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
