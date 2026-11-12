from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from elion.core.memory.enums import InformationNature, SensitivityLevel
from elion.core.memory.temporary_context import TemporaryMemoryContext


@pytest.fixture
def context_data():
    now = datetime.now(timezone.utc)

    return {
        "owner_id": uuid4(),
        "content": "O usuário está viajando nesta semana.",
        "nature": InformationNature.EXPLICIT,
        "sensitivity": SensitivityLevel.COMMON,
        "source_id": uuid4(),
        "purpose": "Contextualizar recomendações durante a viagem.",
        "expires_at": now + timedelta(days=7),
        "created_at": now,
    }


def test_cria_contexto_temporario_valido(context_data):
    context = TemporaryMemoryContext(**context_data)

    assert context.owner_id == context_data["owner_id"]
    assert context.content == context_data["content"]
    assert context.expires_at == context_data["expires_at"]


def test_gera_identificador_automaticamente(context_data):
    context = TemporaryMemoryContext(**context_data)

    assert context.context_id is not None


def test_rejeita_owner_id_invalido(context_data):
    context_data["owner_id"] = "usuario"

    with pytest.raises(TypeError):
        TemporaryMemoryContext(**context_data)


def test_rejeita_source_id_invalido(context_data):
    context_data["source_id"] = "origem"

    with pytest.raises(TypeError):
        TemporaryMemoryContext(**context_data)


def test_rejeita_natureza_invalida(context_data):
    context_data["nature"] = "explicit"

    with pytest.raises(TypeError):
        TemporaryMemoryContext(**context_data)


def test_rejeita_sensibilidade_invalida(context_data):
    context_data["sensitivity"] = "common"

    with pytest.raises(TypeError):
        TemporaryMemoryContext(**context_data)


@pytest.mark.parametrize("content", ["", "   ", None])
def test_rejeita_conteudo_vazio(context_data, content):
    context_data["content"] = content

    with pytest.raises((TypeError, ValueError)):
        TemporaryMemoryContext(**context_data)


@pytest.mark.parametrize("purpose", ["", "   ", None])
def test_rejeita_finalidade_vazia(context_data, purpose):
    context_data["purpose"] = purpose

    with pytest.raises((TypeError, ValueError)):
        TemporaryMemoryContext(**context_data)


def test_rejeita_credenciais(context_data):
    context_data["sensitivity"] = SensitivityLevel.CREDENTIALS

    with pytest.raises(ValueError):
        TemporaryMemoryContext(**context_data)


@pytest.mark.parametrize("field", ["created_at", "expires_at"])
def test_rejeita_data_sem_fuso_horario(context_data, field):
    context_data[field] = datetime.now()

    with pytest.raises(ValueError):
        TemporaryMemoryContext(**context_data)


def test_rejeita_expiracao_igual_a_criacao(context_data):
    context_data["expires_at"] = context_data["created_at"]

    with pytest.raises(ValueError):
        TemporaryMemoryContext(**context_data)


def test_rejeita_expiracao_anterior_a_criacao(context_data):
    context_data["expires_at"] = (
        context_data["created_at"] - timedelta(seconds=1)
    )

    with pytest.raises(ValueError):
        TemporaryMemoryContext(**context_data)


def test_aceita_natureza_inferida_sem_promover_memoria(context_data):
    context_data["nature"] = InformationNature.INFERRED

    context = TemporaryMemoryContext(**context_data)

    assert context.nature == InformationNature.INFERRED


def test_contexto_e_imutavel(context_data):
    context = TemporaryMemoryContext(**context_data)

    with pytest.raises(FrozenInstanceError):
        context.content = "Outro conteúdo"


def test_rejeita_context_id_invalido(context_data):
    context_data["context_id"] = "contexto-invalido"

    with pytest.raises(TypeError):
        TemporaryMemoryContext(**context_data)


def test_rejeita_created_at_none(context_data):
    context_data["created_at"] = None

    with pytest.raises(TypeError):
        TemporaryMemoryContext(**context_data)


def test_rejeita_expires_at_none(context_data):
    context_data["expires_at"] = None

    with pytest.raises(TypeError):
        TemporaryMemoryContext(**context_data)


def test_rejeita_created_at_nao_textual(context_data):
    context_data["created_at"] = "2026-11-12"

    with pytest.raises(TypeError):
        TemporaryMemoryContext(**context_data)


def test_rejeita_expires_at_nao_textual(context_data):
    context_data["expires_at"] = "2026-11-19"

    with pytest.raises(TypeError):
        TemporaryMemoryContext(**context_data)
