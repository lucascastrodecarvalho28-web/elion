import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from uuid import uuid4

from elion.core.assistant import ElionAssistant
from elion.core.execution.metadata import AssistantResult
from elion.interfaces.telegram import (
    TelegramInterface,
    create_telegram_application,
    parse_allowed_user_ids,
    split_message,
)


def make_update(user_id=123, chat_type="private", text="Olá, ELION!"):
    reply = AsyncMock()
    message = SimpleNamespace(text=text, reply_text=reply)

    update = SimpleNamespace(
        effective_message=message,
        effective_user=SimpleNamespace(id=user_id),
        effective_chat=SimpleNamespace(type=chat_type),
    )

    return update, reply


def make_interface():
    assistant = ElionAssistant()
    assistant.process_message_result = Mock(
        return_value=AssistantResult("Resposta de teste.")
    )
    identity_resolver = Mock(return_value=uuid4())

    interface = TelegramInterface(
        assistant=assistant,
        allowed_user_ids=frozenset({123}),
        identity_resolver=identity_resolver,
    )

    return interface, assistant


def test_parse_allowed_user_ids():
    assert parse_allowed_user_ids("123, 456") == frozenset({123, 456})


@pytest.mark.parametrize(
    "value",
    ["", " ", "abc", "123,abc", "0", "-123", "123,,456"],
)
def test_parse_allowed_user_ids_invalidos(value):
    with pytest.raises(ValueError):
        parse_allowed_user_ids(value)


def test_split_message():
    parts = split_message("A" * 9000)

    assert len(parts) == 3
    assert "".join(parts) == "A" * 9000
    assert all(len(part) <= 4096 for part in parts)


def test_split_message_limite_invalido():
    with pytest.raises(ValueError):
        split_message("Texto", limit=0)


def test_split_message_curta_nao_corta():
    assert split_message("Olá, ELION!") == ["Olá, ELION!"]


def test_split_message_exatamente_no_limite():
    message = "A" * 4096

    assert split_message(message) == [message]
    assert split_message("A" * 10, limit=10) == ["A" * 10]


def test_split_message_prefere_espaco_antes_do_limite():
    parts = split_message("hello world again", limit=10)

    assert parts == ["hello", "world", "again"]


def test_split_message_prefere_quebra_de_linha_antes_do_limite():
    parts = split_message("hello\nworld again", limit=10)

    assert parts == ["hello", "world", "again"]


def test_split_message_longa_com_espacos_nao_corta_palavras():
    text = "palavra " * 1000

    parts = split_message(text)

    assert len(parts) > 1
    assert all(0 < len(part) <= 4096 for part in parts)
    assert [word for part in parts for word in part.split()] == text.split()


def test_split_message_longa_sem_espacos_corta_no_limite():
    parts = split_message("A" * 25, limit=10)

    assert parts == ["A" * 10, "A" * 10, "A" * 5]
    assert "".join(parts) == "A" * 25


def test_split_message_espaco_no_inicio_nao_gera_pedaco_vazio():
    message = " abcdefghijklmnop"

    parts = split_message(message, limit=10)

    assert parts == [" abcdefghi", "jklmnop"]
    assert all(parts)
    assert "".join(parts) == message


def test_interface_rejeita_lista_vazia():
    with pytest.raises(ValueError):
        TelegramInterface(ElionAssistant(), frozenset())


def test_interface_rejeita_id_booleano():
    with pytest.raises(ValueError):
        TelegramInterface(ElionAssistant(), frozenset({True}))


def test_usuario_autorizado():
    interface, assistant = make_interface()
    update, reply = make_update()

    asyncio.run(interface.handle_message(update, None))

    interface.identity_resolver.assert_called_once_with("123")
    assistant.process_message_result.assert_called_once_with(
        "Olá, ELION!",
        user_id=str(interface.identity_resolver.return_value),
        owner_id=interface.identity_resolver.return_value,
    )
    reply.assert_awaited_once_with("Resposta de teste.")




def test_identidade_nao_cadastrada_e_bloqueada():
    assistant = ElionAssistant()
    assistant.process_message_result = Mock()
    resolver = Mock(return_value=None)

    interface = TelegramInterface(
        assistant=assistant,
        allowed_user_ids=frozenset({123}),
        identity_resolver=resolver,
    )

    update, reply = make_update()
    asyncio.run(interface.handle_message(update, None))

    resolver.assert_called_once_with("123")
    assistant.process_message_result.assert_not_called()
    reply.assert_awaited_once_with(
        "Sua identidade ainda não está cadastrada no ELION."
    )


def test_falha_no_resolver_bloqueia_processamento():
    assistant = ElionAssistant()
    assistant.process_message_result = Mock()
    resolver = Mock(side_effect=RuntimeError("Falha simulada"))

    interface = TelegramInterface(
        assistant=assistant,
        allowed_user_ids=frozenset({123}),
        identity_resolver=resolver,
    )

    update, reply = make_update()
    asyncio.run(interface.handle_message(update, None))

    resolver.assert_called_once_with("123")
    assistant.process_message_result.assert_not_called()
    reply.assert_awaited_once_with(
        "Não foi possível validar sua identidade no momento."
    )

def test_usuario_nao_autorizado():
    interface, assistant = make_interface()
    update, reply = make_update(user_id=999)

    asyncio.run(interface.handle_message(update, None))

    interface.identity_resolver.assert_not_called()
    assistant.process_message_result.assert_not_called()
    reply.assert_awaited_once_with("Acesso não autorizado.")


def test_grupo_ignorado():
    interface, assistant = make_interface()
    update, reply = make_update(chat_type="group")

    asyncio.run(interface.handle_message(update, None))

    assistant.process_message_result.assert_not_called()
    reply.assert_not_awaited()


def test_mensagem_sem_texto_ignorada():
    interface, assistant = make_interface()
    update, reply = make_update(text=None)

    asyncio.run(interface.handle_message(update, None))

    assistant.process_message_result.assert_not_called()
    reply.assert_not_awaited()


def test_update_incompleto_ignorado():
    interface, assistant = make_interface()

    update = SimpleNamespace(
        effective_message=None,
        effective_user=None,
        effective_chat=None,
    )

    asyncio.run(interface.handle_message(update, None))

    assistant.process_message_result.assert_not_called()


def test_resposta_longa_dividida():
    interface, assistant = make_interface()
    assistant.process_message_result.return_value = AssistantResult("B" * 9000)
    update, reply = make_update()

    asyncio.run(interface.handle_message(update, None))

    assert reply.await_count == 3

    parts = [call.args[0] for call in reply.await_args_list]

    assert "".join(parts) == "B" * 9000
    assert all(len(part) <= 4096 for part in parts)


def test_erro_no_assistant():
    interface, assistant = make_interface()
    assistant.process_message_result.side_effect = RuntimeError("Erro interno")
    update, reply = make_update()

    asyncio.run(interface.handle_message(update, None))

    reply.assert_awaited_once_with(
        "O ELION encontrou um erro ao processar sua mensagem."
    )


def test_falha_ao_enviar_resposta():
    interface, assistant = make_interface()
    update, reply = make_update()
    reply.side_effect = RuntimeError("Falha simulada")

    asyncio.run(interface.handle_message(update, None))

    reply.assert_awaited_once()


def test_factory_rejeita_token_vazio():
    with pytest.raises(ValueError):
        create_telegram_application(
            ElionAssistant(),
            "",
            frozenset({123}),
        )


def test_factory_cria_aplicacao():
    application = create_telegram_application(
        ElionAssistant(),
        "123456:TEST_TOKEN",
        frozenset({123}),
    )

    assert application is not None
    assert len(application.handlers[0]) == 6
    assert application.update_processor.max_concurrent_updates == 1
    assert all(bool(handler.block) for handler in application.handlers[0])


def test_timeout_no_telegram_responde_texto_amigavel_e_libera_sessao():
    from threading import Event
    from elion.core.conversation.manager import SessionManager
    from elion.core.conversation.storage import InMemoryConversationStorage
    from elion.core.providers.base import BaseAIProvider, ProviderResult

    entered = Event()
    release = Event()
    finished = Event()

    class SlowProvider(BaseAIProvider):
        provider_name = "slow-telegram"
        model_name = "modelo"

        def __init__(self):
            self.calls = 0

        def generate_response(self, message):
            return "não usado"

        def generate_conversation_result(self, messages):
            self.calls += 1
            message = messages[-1]["content"]
            if message == "Olá, ELION!":
                entered.set()
                assert release.wait(timeout=5)
                finished.set()
                return ProviderResult("Resposta atrasada")
            return ProviderResult(f"Resposta: {message}")

    provider = SlowProvider()
    manager = SessionManager(storage=InMemoryConversationStorage())
    assistant = ElionAssistant(
        provider=provider,
        session_manager=manager,
        provider_timeout_seconds=0.01,
    )
    owner = uuid4()
    interface = TelegramInterface(
        assistant=assistant,
        allowed_user_ids=frozenset({123}),
        identity_resolver=Mock(return_value=owner),
    )

    async def run():
        update, reply = make_update(text="Olá, ELION!")
        await asyncio.wait_for(interface.handle_message(update, None), timeout=5)
        reply.assert_awaited_once_with(
            "O provedor de IA demorou demais para responder."
        )
        assert entered.is_set()
        assert provider.calls == 1

        second_update, second_reply = make_update(text="Depois")
        await asyncio.wait_for(
            interface.handle_message(second_update, None), timeout=5
        )
        second_reply.assert_awaited_once_with("Resposta: Depois")
        assert provider.calls == 2

        session = manager.get_or_create_main_session(str(owner))
        history = manager.get_history(str(owner), session.session_id)
        assert [(item.role, item.content) for item in history] == [
            ("user", "Depois"),
            ("assistant", "Resposta: Depois"),
        ]

    try:
        asyncio.run(run())
        release.set()
        assert finished.wait(timeout=5)
        session = manager.get_or_create_main_session(str(owner))
        history = manager.get_history(str(owner), session.session_id)
        assert [(item.role, item.content) for item in history] == [
            ("user", "Depois"),
            ("assistant", "Resposta: Depois"),
        ]
    finally:
        release.set()
        manager.close()
