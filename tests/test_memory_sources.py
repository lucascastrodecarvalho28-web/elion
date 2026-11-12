from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from elion.core.memory.enums import SourceType
from elion.core.memory.sources import MemorySource


def criar_fonte(**overrides):
    dados = {
        "owner_id": uuid4(),
        "source_type": SourceType.CONVERSATION,
        "source_reference": "conversation:123",
    }
    dados.update(overrides)
    return MemorySource(**dados)


def test_cria_fonte_valida():
    source = criar_fonte()

    assert source.source_type == SourceType.CONVERSATION
    assert source.source_reference == "conversation:123"


def test_gera_identificador_unico():
    first = criar_fonte()
    second = criar_fonte()

    assert first.source_id != second.source_id


def test_exige_owner_id_uuid():
    with pytest.raises(TypeError):
        criar_fonte(owner_id="usuario-1")


def test_exige_source_id_uuid():
    with pytest.raises(TypeError):
        criar_fonte(source_id="fonte-1")


def test_rejeita_tipo_de_origem_invalido():
    with pytest.raises(TypeError):
        criar_fonte(source_type="conversation")


def test_rejeita_referencia_vazia():
    with pytest.raises(ValueError):
        criar_fonte(source_reference="  ")


def test_rejeita_referencia_nao_textual():
    with pytest.raises(ValueError):
        criar_fonte(source_reference=123)


def test_permite_descricao_opcional():
    source = criar_fonte()

    assert source.description is None


def test_rejeita_descricao_vazia():
    with pytest.raises(ValueError):
        criar_fonte(description="  ")


def test_rejeita_descricao_nao_textual():
    with pytest.raises(TypeError):
        criar_fonte(description=123)


def test_rejeita_data_sem_fuso_horario():
    with pytest.raises(ValueError):
        criar_fonte(created_at=datetime.now())


def test_fonte_e_imutavel():
    source = criar_fonte()

    with pytest.raises(FrozenInstanceError):
        source.source_reference = "conversation:456"


def test_fonte_tem_data_utc_por_padrao():
    source = criar_fonte()

    assert source.created_at.tzinfo == timezone.utc


def test_rejeita_created_at_none():
    with pytest.raises(TypeError):
        criar_fonte(created_at=None)


def test_rejeita_created_at_nao_textual():
    with pytest.raises(TypeError):
        criar_fonte(created_at="2026-11-12")


def test_aceita_referencia_com_conteudo():
    source = criar_fonte(
        source_reference="conversation:abc-123"
    )

    assert source.source_reference == "conversation:abc-123"


def test_rejeita_source_reference_vazia_apos_espacos():
    with pytest.raises(ValueError):
        criar_fonte(source_reference="   ")
