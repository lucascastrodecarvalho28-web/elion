from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from elion.core.memory.versions import MemoryVersion


def criar_versao(**overrides):
    dados = {
        "memory_id": uuid4(),
        "version_number": 1,
        "content": "O ELION está sendo desenvolvido em Python.",
        "confidence": 1.0,
    }
    dados.update(overrides)
    return MemoryVersion(**dados)


def test_cria_versao_valida():
    version = criar_versao()

    assert version.version_number == 1
    assert version.confidence == 1.0
    assert version.content.startswith("O ELION")


def test_gera_identificador_unico():
    first = criar_versao()
    second = criar_versao()

    assert first.version_id != second.version_id


def test_exige_memory_id_uuid():
    with pytest.raises(TypeError):
        criar_versao(memory_id="memoria-1")


def test_rejeita_numero_de_versao_nao_positivo():
    with pytest.raises(ValueError):
        criar_versao(version_number=0)


def test_rejeita_numero_de_versao_booleano():
    with pytest.raises(TypeError):
        criar_versao(version_number=True)


def test_rejeita_conteudo_vazio():
    with pytest.raises(ValueError):
        criar_versao(content="  ")


def test_rejeita_confianca_fora_do_intervalo():
    with pytest.raises(ValueError):
        criar_versao(confidence=1.5)


def test_rejeita_confianca_nao_numerica():
    with pytest.raises(TypeError):
        criar_versao(confidence="alta")


def test_rejeita_data_sem_fuso_horario():
    with pytest.raises(ValueError):
        criar_versao(created_at=datetime.now())


def test_converte_fontes_para_tupla():
    source_id = uuid4()
    sources = [source_id]

    version = criar_versao(source_ids=sources)
    sources.append(uuid4())

    assert isinstance(version.source_ids, tuple)
    assert version.source_ids == (source_id,)


def test_rejeita_identificadores_de_fonte_invalidos():
    with pytest.raises(TypeError):
        criar_versao(source_ids=["fonte-invalida"])


def test_rejeita_fontes_repetidas():
    source_id = uuid4()

    with pytest.raises(ValueError):
        criar_versao(source_ids=(source_id, source_id))


def test_rejeita_versao_anterior_invalida():
    version_id = uuid4()

    with pytest.raises(ValueError):
        criar_versao(
            version_id=version_id,
            previous_version_id=version_id,
        )


def test_versao_e_imutavel():
    version = criar_versao()

    with pytest.raises(FrozenInstanceError):
        version.content = "Novo conteúdo"


def test_versao_tem_data_utc_por_padrao():
    version = criar_versao()

    assert version.created_at.tzinfo == timezone.utc


@pytest.mark.parametrize(
    "confidence",
    [float("nan"), float("inf"), -float("inf")],
)
def test_rejeita_confianca_nao_finita(confidence):
    with pytest.raises(ValueError):
        criar_versao(confidence=confidence)


def test_normaliza_confianca_inteira():
    version = criar_versao(confidence=1)

    assert version.confidence == 1.0
    assert isinstance(version.confidence, float)


def test_rejeita_version_id_invalido():
    with pytest.raises(TypeError):
        criar_versao(version_id="versao-invalida")


def test_rejeita_previous_version_id_invalido():
    with pytest.raises(TypeError):
        criar_versao(previous_version_id="versao-anterior")


def test_rejeita_created_at_invalido():
    with pytest.raises(TypeError):
        criar_versao(created_at="2026-11-12")


def test_rejeita_created_at_none():
    with pytest.raises(TypeError):
        criar_versao(created_at=None)


def test_aceita_versao_com_anterior():
    previous_id = uuid4()

    version = criar_versao(
        version_number=2,
        previous_version_id=previous_id,
    )

    assert version.previous_version_id == previous_id


def test_rejeita_content_nao_textual():
    with pytest.raises(ValueError):
        criar_versao(content=123)
