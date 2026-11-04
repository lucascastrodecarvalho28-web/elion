import pytest


import sys
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")

)

from elion.core.providers.base import BaseAIProvider
from elion.core.providers.mock import MockAIProvider
from elion.core.assistant import ElionAssistant
from elion.core.providers.factory import create_provider


def test_mensagem_normal():
    assistant = ElionAssistant()

    resposta = assistant.process_message("Olá, ELION!")

    assert resposta == "Recebi sua mensagem: Olá, ELION!"


def test_mensagem_vazia():
    assistant = ElionAssistant()

    resposta = assistant.process_message("   ")

    assert resposta == "Por favor, envie uma mensagem."


def test_entrada_invalida():
    assistant = ElionAssistant()

    resposta = assistant.process_message(123)

    assert resposta == "Erro: a mensagem precisa ser um texto."






def test_provedor_abstrato_nao_pode_ser_instanciado():
    with pytest.raises(TypeError):
        BaseAIProvider()


def test_mock_provider():
    provider = MockAIProvider()

    resposta = provider.generate_response("Olá, ELION!")

    assert resposta == "Resposta simulada: Olá, ELION!"


def test_assistant_com_provedor():
    provider = MockAIProvider()
    assistant = ElionAssistant(provider=provider)

    resposta = assistant.process_message("Olá, ELION!")

    assert resposta == "Resposta simulada: Olá, ELION!"

def test_factory_cria_mock_provider():
    provider = create_provider("mock")

    assert isinstance(provider, MockAIProvider)


def test_factory_provedor_inexistente():
    with pytest.raises(ValueError):
        create_provider("inexistente")


def test_factory_nome_invalido():
    with pytest.raises(TypeError):
        create_provider(123)