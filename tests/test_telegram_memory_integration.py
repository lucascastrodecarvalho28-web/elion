import asyncio
from contextlib import closing
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from elion.core.assistant import ElionAssistant
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.models import ConversationMessage
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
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


@pytest.mark.parametrize("cancel_first", [False, True], ids=["overlap", "cancelled"])
def test_handlers_sobrepostos_isolam_identidades_e_historicos(tmp_path, cancel_first):
    identities = {"123": uuid4(), "456": uuid4()}
    memory_by_owner = {
        identities["123"]: "Memória privada 123",
        identities["456"]: "Memória privada 456",
    }

    memory_ids_by_owner = {
        identities["123"]: uuid4(),
        identities["456"]: uuid4(),
    }

    class MemoryRepositoryStub:
        def list_active_memories(self, owner_id):
            return [
                (
                    SimpleNamespace(memory_id=memory_ids_by_owner[owner_id]),
                    SimpleNamespace(content=memory_by_owner[owner_id]),
                )
            ]

    async def run(manager):
        loop = asyncio.get_running_loop()
        first_started = asyncio.Event()
        release_first = Event()

        class BlockingProvider(IntegrationProvider):
            def generate_conversation(self, messages):
                if messages[-1]["content"] == "Turno 123":
                    loop.call_soon_threadsafe(first_started.set)
                    assert release_first.wait(timeout=10)
                return super().generate_conversation(messages)

        provider = BlockingProvider()
        assistant = ElionAssistant(
            provider=provider,
            session_manager=manager,
            memory_repository=MemoryRepositoryStub(),
        )
        interface = TelegramInterface(
            assistant=assistant,
            allowed_user_ids=frozenset({123, 456}),
            identity_resolver=identities.get,
        )

        first_update, first_reply = make_update(123, "Turno 123")
        second_update, second_reply = make_update(456, "Turno 456")
        first = asyncio.create_task(interface.handle_message(first_update, None))
        try:
            await asyncio.wait_for(first_started.wait(), timeout=5)
            if cancel_first:
                first.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await first

            await asyncio.wait_for(
                interface.handle_message(second_update, None), timeout=5
            )
            short_id_123 = str(memory_ids_by_owner[identities["123"]])[:8]
            short_id_456 = str(memory_ids_by_owner[identities["456"]])[:8]
            second_reply.assert_awaited_once_with(
                f"Resposta: Turno 456\n\n_(Memória usada: {short_id_456} — /memorias para ver)_"
            )
            assert short_id_123 not in second_reply.await_args.args[0]
            assert first.done() == cancel_first
            first_reply.assert_not_awaited()

            first_id = str(identities["123"])
            first_session = manager.get_or_create_main_session(first_id)
            assert [
                item.content
                for item in manager.get_history(first_id, first_session.session_id)
            ] == ["Histórico privado 123", "Resposta anterior 123"]
        finally:
            release_first.set()
            if not first.cancelled():
                await asyncio.wait_for(first, timeout=5)

        return provider, first_reply

    storage = SQLiteConversationStorage(str(tmp_path / "telegram.db"))
    with closing(SessionManager(storage=storage)) as manager:
        for external_id, owner in identities.items():
            user_id = str(owner)
            session = manager.get_or_create_main_session(user_id)
            manager.add_messages(
                user_id,
                session.session_id,
                [
                    ConversationMessage("user", f"Histórico privado {external_id}"),
                    ConversationMessage("assistant", f"Resposta anterior {external_id}"),
                ],
            )

        # asyncio.run aguarda a thread que já tinha começado antes do cancelamento.
        provider, first_reply = asyncio.run(run(manager))
        if cancel_first:
            first_reply.assert_not_awaited()
        else:
            short_id_123 = str(memory_ids_by_owner[identities["123"]])[:8]
            short_id_456 = str(memory_ids_by_owner[identities["456"]])[:8]
            first_reply.assert_awaited_once_with(
                f"Resposta: Turno 123\n\n_(Memória usada: {short_id_123} — /memorias para ver)_"
            )
            assert short_id_456 not in first_reply.await_args.args[0]

        assert len(provider.conversations) == 2
        for external_id, conversation in zip(("456", "123"), provider.conversations):
            other_id = "123" if external_id == "456" else "456"
            assert memory_by_owner[identities[external_id]] in conversation[0]["content"]
            assert memory_by_owner[identities[other_id]] not in conversation[0]["content"]
            expected_history = [
                ("user", f"Histórico privado {external_id}"),
                ("assistant", f"Resposta anterior {external_id}"),
                ("user", f"Turno {external_id}"),
            ]
            assert [
                (item["role"], item["content"]) for item in conversation[1:]
            ] == expected_history

            user_id = str(identities[external_id])
            session = manager.get_or_create_main_session(user_id)
            assert [
                (item.role, item.content)
                for item in manager.get_history(user_id, session.session_id)
            ] == expected_history + [("assistant", f"Resposta: Turno {external_id}")]
