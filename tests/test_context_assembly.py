import pytest

from elion.core.context.assembly import ContextAssembly
from elion.core.conversation.models import ConversationMessage


def test_monta_historico_com_mensagem_atual():
    history = [
        ConversationMessage("user", "Olá."),
        ConversationMessage("assistant", "Olá!"),
    ]

    result = ContextAssembly().assemble(history, "Como você está?")

    assert len(result) == 3
    assert result[-1] == {
        "role": "user",
        "content": "Como você está?",
    }


def test_limita_quantidade_preservando_turnos_completos():
    history = [
        ConversationMessage("user", "Mensagem 1"),
        ConversationMessage("assistant", "Resposta 1"),
        ConversationMessage("user", "Mensagem 2"),
        ConversationMessage("assistant", "Resposta 2"),
    ]

    result = ContextAssembly(max_messages=3).assemble(
        history,
        "Mensagem atual",
    )

    assert len(result) == 3
    assert [message["role"] for message in result] == [
        "user", "assistant", "user"
    ]
    assert [message["content"] for message in result] == [
        "Mensagem 2", "Resposta 2", "Mensagem atual"
    ]


def test_limite_sem_espaco_para_turno_completo_preserva_mensagem_atual():
    history = [
        ConversationMessage("user", "Pergunta anterior"),
        ConversationMessage("assistant", "Resposta anterior"),
    ]

    result = ContextAssembly(max_messages=2).assemble(
        history,
        "Mensagem atual",
    )

    assert result == [
        {"role": "user", "content": "Mensagem atual"}
    ]


def test_limite_quatro_nao_separa_turnos():
    history = [
        ConversationMessage("user", "Pergunta 1"),
        ConversationMessage("assistant", "Resposta 1"),
        ConversationMessage("user", "Pergunta 2"),
        ConversationMessage("assistant", "Resposta 2"),
    ]

    result = ContextAssembly(max_messages=4).assemble(
        history,
        "Pergunta atual",
    )

    assert len(result) == 3
    assert [message["content"] for message in result] == [
        "Pergunta 2", "Resposta 2", "Pergunta atual"
    ]

def test_nao_inicia_com_resposta_sem_pergunta():
    history = [
        ConversationMessage("user", "Mensagem antiga"),
        ConversationMessage("assistant", "Resposta antiga"),
        ConversationMessage("user", "Mensagem recente"),
        ConversationMessage("assistant", "Resposta recente"),
    ]

    result = ContextAssembly(max_messages=3).assemble(
        history,
        "Nova mensagem",
    )

    assert result[0]["role"] == "user"
    assert result[-1]["content"] == "Nova mensagem"


def test_mantem_mensagem_atual_com_limite_um():
    result = ContextAssembly(max_messages=1).assemble(
        [],
        "Mensagem atual",
    )

    assert result == [
        {"role": "user", "content": "Mensagem atual"}
    ]


def test_nao_modifica_historico_original():
    history = [
        ConversationMessage("user", "Olá."),
        ConversationMessage("assistant", "Oi."),
    ]

    original = list(history)

    ContextAssembly(max_messages=2).assemble(
        history,
        "Tudo bem?",
    )

    assert history == original


def test_rejeita_historico_invalido():
    with pytest.raises(TypeError):
        ContextAssembly().assemble(["mensagem inválida"], "Olá")


def test_rejeita_mensagem_atual_vazia():
    with pytest.raises(ValueError):
        ContextAssembly().assemble([], "   ")


def test_rejeita_limite_invalido():
    with pytest.raises(ValueError):
        ContextAssembly(max_messages=0)


def test_rejeita_limite_booleano():
    with pytest.raises(TypeError):
        ContextAssembly(max_messages=True)
