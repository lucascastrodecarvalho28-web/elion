import pytest

from elion.core.conversation.models import (
    ConversationMessage,
    ConversationSession,
)
from elion.core.conversation.manager import SessionManager


def test_mensagem_valida():
    message = ConversationMessage(role="user", content="Olá!")

    assert message.role == "user"
    assert message.content == "Olá!"


def test_rejeita_papel_invalido():
    with pytest.raises(ValueError):
        ConversationMessage(role="system", content="Instrução")


def test_rejeita_conteudo_vazio():
    with pytest.raises(ValueError):
        ConversationMessage(role="user", content="  ")


def test_sessao_gera_identificador_unico():
    first = ConversationSession(user_id="usuario-1")
    second = ConversationSession(user_id="usuario-1")

    assert first.session_id != second.session_id


def test_cria_sessao_principal():
    manager = SessionManager()

    first = manager.get_or_create_main_session("usuario-1")
    second = manager.get_or_create_main_session("usuario-1")

    assert first.session_id == second.session_id


def test_usuarios_recebem_sessoes_separadas():
    manager = SessionManager()

    user_a = manager.get_or_create_main_session("usuario-a")
    user_b = manager.get_or_create_main_session("usuario-b")

    assert user_a.session_id != user_b.session_id


def test_impede_acesso_a_sessao_de_outro_usuario():
    manager = SessionManager()
    session = manager.get_or_create_main_session("usuario-a")

    with pytest.raises(LookupError):
        manager.get_session("usuario-b", session.session_id)


def test_adiciona_e_recupera_historico():
    manager = SessionManager()
    session = manager.get_or_create_main_session("usuario-1")

    message = ConversationMessage(role="user", content="Olá!")
    manager.add_message("usuario-1", session.session_id, message)

    history = manager.get_history("usuario-1", session.session_id)

    assert len(history) == 1
    assert history[0].content == "Olá!"


def test_limita_quantidade_de_mensagens():
    manager = SessionManager(max_messages=2)
    session = manager.get_or_create_main_session("usuario-1")

    for number in range(3):
        manager.add_message(
            "usuario-1",
            session.session_id,
            ConversationMessage(
                role="user",
                content=f"Mensagem {number}",
            ),
        )

    history = manager.get_history("usuario-1", session.session_id)

    assert len(history) == 2
    assert history[0].content == "Mensagem 1"


def test_rejeita_limite_invalido():
    with pytest.raises(ValueError):
        SessionManager(max_messages=1)


def test_historico_retorna_copia():
    manager = SessionManager()
    session = manager.get_or_create_main_session("usuario-1")

    history = manager.get_history("usuario-1", session.session_id)
    history.append(ConversationMessage(role="user", content="Externa"))

    assert manager.get_history(
        "usuario-1",
        session.session_id,
    ) == []
