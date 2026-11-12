from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from elion.core.memory.enums import MemoryRelationType
from elion.core.memory.relations import MemoryRelation


def criar_relacao(**overrides):
    dados = {
        "owner_id": uuid4(),
        "source_memory_id": uuid4(),
        "target_memory_id": uuid4(),
        "relation_type": MemoryRelationType.RELATED_TO,
    }
    dados.update(overrides)
    return MemoryRelation(**dados)


def test_cria_relacao_valida():
    relation = criar_relacao()

    assert relation.relation_type == MemoryRelationType.RELATED_TO


def test_gera_identificador_unico():
    first = criar_relacao()
    second = criar_relacao()

    assert first.relation_id != second.relation_id


def test_exige_owner_id_uuid():
    with pytest.raises(TypeError):
        criar_relacao(owner_id="usuario-1")


def test_exige_source_memory_id_uuid():
    with pytest.raises(TypeError):
        criar_relacao(source_memory_id="memoria-1")


def test_exige_target_memory_id_uuid():
    with pytest.raises(TypeError):
        criar_relacao(target_memory_id="memoria-2")


def test_rejeita_relacao_da_memoria_com_ela_mesma():
    memory_id = uuid4()

    with pytest.raises(ValueError):
        criar_relacao(
            source_memory_id=memory_id,
            target_memory_id=memory_id,
        )


def test_rejeita_tipo_de_relacao_invalido():
    with pytest.raises(TypeError):
        criar_relacao(relation_type="related_to")


def test_rejeita_data_sem_fuso_horario():
    with pytest.raises(ValueError):
        criar_relacao(created_at=datetime.now())


def test_relacao_e_imutavel():
    relation = criar_relacao()

    with pytest.raises(FrozenInstanceError):
        relation.relation_type = MemoryRelationType.SUPPORTS


def test_relacao_tem_data_utc_por_padrao():
    relation = criar_relacao()

    assert relation.created_at.tzinfo == timezone.utc


def test_rejeita_relation_id_invalido():
    with pytest.raises(TypeError):
        criar_relacao(relation_id="relacao-invalida")


def test_rejeita_created_at_none():
    with pytest.raises(TypeError):
        criar_relacao(created_at=None)


def test_rejeita_created_at_nao_textual():
    with pytest.raises(TypeError):
        criar_relacao(created_at="2026-11-12")


def test_permite_relacoes_direcionais():
    relation = criar_relacao(
        relation_type=MemoryRelationType.SUPPORTS,
    )

    assert relation.relation_type == MemoryRelationType.SUPPORTS
