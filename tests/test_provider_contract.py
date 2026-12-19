import pytest

from elion.core.providers.base import BaseAIProvider


class ConcreteTestProvider(BaseAIProvider):
    provider_name = "test"
    model_name = "test-model"

    def generate_response(self, message: str) -> str:
        return f"Resposta: {message}"


def test_base_provider_nao_pode_ser_instanciado():
    with pytest.raises(TypeError):
        BaseAIProvider()


def test_provider_id_combina_provider_e_modelo():
    provider = ConcreteTestProvider()

    assert provider.provider_id == "test:test-model"

def test_provider_retorna_capacidades_desconhecidas():
    provider = ConcreteTestProvider()

    assert provider.capabilities.streaming is None
    assert provider.capabilities.tools is None
    assert provider.capabilities.vision is None
    assert provider.capabilities.audio_input is None
    assert provider.capabilities.audio_output is None
    assert provider.capabilities.structured_output is None


@pytest.mark.parametrize(
    "messages",
    [
        [
            {"role": "user", "content": "   "},
        ],
        [
            {"role": "user", "content": "Olá"},
            {"role": "assistant", "content": "\t\n  "},
            {"role": "user", "content": "Continua"},
        ],
    ],
)
def test_base_provider_rejeita_conteudo_so_com_espacos(messages):
    provider = ConcreteTestProvider()

    with pytest.raises(ValueError, match="mensagem inválida"):
        provider.generate_conversation(messages)


def test_base_provider_rejeita_historico_terminado_em_assistant():
    provider = ConcreteTestProvider()

    with pytest.raises(
        ValueError,
        match="A última mensagem precisa ser do usuário",
    ):
        provider.generate_conversation([
            {"role": "user", "content": "Olá"},
            {"role": "assistant", "content": "Resposta"},
        ])


def test_base_provider_usa_ultima_mensagem_do_usuario():
    provider = ConcreteTestProvider()

    response = provider.generate_conversation([
        {"role": "user", "content": "Olá"},
        {"role": "assistant", "content": "Resposta anterior"},
        {"role": "user", "content": "Tudo bem?"},
    ])

    assert response == "Resposta: Tudo bem?"


def test_resultado_base_preserva_texto_e_retorna_uso_ausente():
    provider = ConcreteTestProvider()
    messages = [{"role": "user", "content": "Olá"}]

    result = provider.generate_conversation_result(messages)

    assert result.response == provider.generate_conversation(messages)
    assert result.usage is None
