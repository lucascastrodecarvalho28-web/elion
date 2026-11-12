from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from elion.core.memory.enums import (
    InformationNature,
    MemoryCategory,
    MemoryStatus,
    SensitivityLevel,
)
from elion.core.memory.models import Memory


def criar_memoria(**overrides):
    dados = {
        "owner_id": uuid4(),
        "category": MemoryCategory.PROJECT,
        "nature": InformationNature.EXPLICIT,
        "sensitivity": SensitivityLevel.COMMON,
        "current_version_id": uuid4(),
    }
    dados.update(overrides)
    return Memory(**dados)


def test_cria_memoria_valida():
    memory = criar_memoria()

    assert memory.category == MemoryCategory.PROJECT
    assert memory.nature == InformationNature.EXPLICIT
    assert memory.status == MemoryStatus.PENDING


def test_gera_identificador_unico():
    first = criar_memoria()
    second = criar_memoria()

    assert first.memory_id != second.memory_id


def test_exige_owner_id_uuid():
    with pytest.raises(TypeError):
        criar_memoria(owner_id="usuario-1")


def test_exige_current_version_id_uuid():
    with pytest.raises(TypeError):
        criar_memoria(current_version_id="versao-1")


def test_rejeita_categoria_invalida():
    with pytest.raises(TypeError):
        criar_memoria(category="project")


def test_rejeita_data_sem_fuso_horario():
    with pytest.raises(ValueError):
        criar_memoria(created_at=datetime.now())


def test_rejeita_updated_at_anterior_a_created_at():
    now = datetime.now(timezone.utc)

    with pytest.raises(ValueError):
        criar_memoria(
            created_at=now,
            updated_at=now - timedelta(seconds=1),
        )


def test_rejeita_validade_invertida():
    now = datetime.now(timezone.utc)

    with pytest.raises(ValueError):
        criar_memoria(
            valid_from=now,
            valid_until=now - timedelta(days=1),
        )


def test_permite_memoria_sem_data_de_validade():
    memory = criar_memoria()

    assert memory.valid_from is None
    assert memory.valid_until is None


def test_memoria_e_imutavel():
    memory = criar_memoria()

    with pytest.raises(FrozenInstanceError):
        memory.status = MemoryStatus.ACTIVE


def test_rejeita_created_at_none():
    with pytest.raises(TypeError):
        criar_memoria(created_at=None)


def test_rejeita_updated_at_none():
    with pytest.raises(TypeError):
        criar_memoria(updated_at=None)


def test_rejeita_created_at_nao_datetime():
    with pytest.raises(TypeError):
        criar_memoria(created_at="2026-11-12")


def test_rejeita_updated_at_nao_datetime():
    with pytest.raises(TypeError):
        criar_memoria(updated_at="2026-11-12")


def test_permite_apenas_valid_from():
    now = datetime.now(timezone.utc)
    memory = criar_memoria(valid_from=now)

    assert memory.valid_from == now
    assert memory.valid_until is None


def test_permite_apenas_valid_until():
    now = datetime.now(timezone.utc)
    memory = criar_memoria(valid_until=now + timedelta(days=7))

    assert memory.valid_from is None
    assert memory.valid_until == now + timedelta(days=7)
