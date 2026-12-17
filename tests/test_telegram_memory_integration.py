import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from elion.core.assistant import ElionAssistant
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.storage import InMemoryConversationStorage
from elion.core.providers.base import BaseAIProvider
from elion.interfaces.telegram import TelegramInterface


class IntegrationProvider(BaseAIProvider):
    provider_name = "test"
    model_name = "integration"

    def __init__(self):
        self.conversations = []

    def generate_response(self, message):
        return f"Resposta: {message}"

    def generate_conversation(self, messages):
        self.conversations.append([dict(item) for item in messages])
        return f"Resposta: {messages[-1]['content']}"


def make_update(user_id, text):
    reply = AsyncMock()

    update = SimpleNamespace(
        effective_message=SimpleNamespace(
            text=text,
            reply_text=reply,
        ),
        effective_user=SimpleNamespace(id=user_id),
        effective_chat=SimpleNamespace(type="private"),
    )

    return update, reply


def make_integration():
    identities = {
        "123": uuid4(),
        "456": uuid4(),
    }

    provider = IntegrationProvider()
    storage = InMemoryConversationStorage()
    session_manager = SessionManager(storage=storage)

    assistant = ElionAssistant(
        provider=provider,
        session_manager=session_manager,
    )

    interface = TelegramInterface(
        assistant=assistant,
        allowed_user_ids=frozenset({123, 456}),
        identity_resolver=lambda external_id: identities.get(external_id),
    )

    return interface, provider, session_manager, identities


def test_telegram_preserva_historico_do_mesmo_usuario():
    interface, provider, session_manager, identities = make_integration()

    update1, reply1 = make_update(123, "Meu nome é Lucas.")
    update2, reply2 = make_update(123, "Qual é o meu nome?")

    asyncio.run(interface.handle_message(update1, None))
    asyncio.run(interface.handle_message(update2, None))

    assert len(provider.conversations) == 2

    primeira_conversa = provider.conversations[0]
    segunda_conversa = provider.conversations[1]

    assert any(
        item["role"] == "user"
        and item["content"] == "Meu nome é Lucas."
        for item in primeira_conversa
    )

    assert any(
        item["role"] == "user"
        and item["content"] == "Meu nome é Lucas."
        for item in segunda_conversa
    )

    assert any(
        item["role"] == "assistant"
        and item["content"] == "Resposta: Meu nome é Lucas."
        for item in segunda_conversa
    )

    assert any(
        item["role"] == "user"
        and item["content"] == "Qual é o meu nome?"
        for item in segunda_conversa
    )

    session = session_manager.get_or_create_main_session(
        str(identities["123"])
    )

    history = session_manager.get_history(
        str(identities["123"]),
        session.session_id,
    )

    assert len(history) == 4
    reply1.assert_awaited_once()
    reply2.assert_awaited_once()


def test_telegram_isola_historico_entre_usuarios():
    interface, provider, session_manager, identities = make_integration()

    update1, reply1 = make_update(123, "Informação privada do usuário 123.")
    update2, reply2 = make_update(456, "Mensagem do usuário 456.")

    asyncio.run(interface.handle_message(update1, None))
    asyncio.run(interface.handle_message(update2, None))

    assert len(provider.conversations) == 2

    conversa_usuario_123 = provider.conversations[0]
    conversa_usuario_456 = provider.conversations[1]

    assert any(
        item["content"] == "Informação privada do usuário 123."
        for item in conversa_usuario_123
    )

    assert any(
        item["content"] == "Mensagem do usuário 456."
        for item in conversa_usuario_456
    )

    assert not any(
        item["content"] == "Informação privada do usuário 123."
        for item in conversa_usuario_456
    )

    assert not any(
        item["content"] == "Mensagem do usuário 456."
        for item in conversa_usuario_123
    )

    session_123 = session_manager.get_or_create_main_session(
        str(identities["123"])
    )
    session_456 = session_manager.get_or_create_main_session(
        str(identities["456"])
    )

    assert session_123.session_id != session_456.session_id

    reply1.assert_awaited_once()
    reply2.assert_awaited_once()


def test_telegram_recupera_conversa_sqlite_apos_reinicializacao(tmp_path):
    database = tmp_path / "elion.db"
    internal_user_id = uuid4()

    resolver = lambda external_id: (
        internal_user_id if external_id == "123" else None
    )

    # Primeira execução do ELION.
    first_provider = IntegrationProvider()
    first_storage = SQLiteConversationStorage(str(database))
    first_manager = SessionManager(storage=first_storage)

    first_assistant = ElionAssistant(
        provider=first_provider,
        session_manager=first_manager,
    )

    first_interface = TelegramInterface(
        assistant=first_assistant,
        allowed_user_ids=frozenset({123}),
        identity_resolver=resolver,
    )

    update1, reply1 = make_update(123, "Meu nome é Lucas.")

    asyncio.run(first_interface.handle_message(update1, None))

    reply1.assert_awaited_once()

    # Simula o encerramento do processo e da conexão SQLite.
    first_storage.close()

    # Segunda execução: nova conexão e novas instâncias.
    second_provider = IntegrationProvider()
    second_storage = SQLiteConversationStorage(str(database))
    second_manager = SessionManager(storage=second_storage)

    second_assistant = ElionAssistant(
        provider=second_provider,
        session_manager=second_manager,
    )

    second_interface = TelegramInterface(
        assistant=second_assistant,
        allowed_user_ids=frozenset({123}),
        identity_resolver=resolver,
    )

    try:
        update2, reply2 = make_update(123, "Qual é o meu nome?")

        asyncio.run(second_interface.handle_message(update2, None))

        reply2.assert_awaited_once()

        assert len(second_provider.conversations) == 1

        recovered_history = second_provider.conversations[0]

        assert any(
            item["role"] == "user"
            and item["content"] == "Meu nome é Lucas."
            for item in recovered_history
        )

        assert any(
            item["role"] == "assistant"
            and item["content"] == "Resposta: Meu nome é Lucas."
            for item in recovered_history
        )

        assert any(
            item["role"] == "user"
            and item["content"] == "Qual é o meu nome?"
            for item in recovered_history
        )

    finally:
        second_storage.close()
