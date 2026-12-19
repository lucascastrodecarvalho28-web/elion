from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event, RLock

import pytest

from elion.core.assistant import ElionAssistant
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
from elion.core.providers.base import BaseAIProvider


class PersistentTestProvider(BaseAIProvider):
    provider_name = "persistent-test"
    model_name = "test-model"

    def __init__(self):
        self.conversations = []

    def generate_response(self, message):
        return f"Resposta: {message}"

    def generate_conversation(self, messages):
        self.conversations.append(list(messages))
        return f"Resposta: {messages[-1]['content']}"


def test_assistant_recovers_history_after_restart(tmp_path, monkeypatch):
    database = tmp_path / "elion.db"

    monkeypatch.setenv("ELION_STORAGE_BACKEND", "sqlite")
    monkeypatch.setenv("ELION_DATABASE_PATH", str(database))

    first_provider = PersistentTestProvider()
    first_assistant = ElionAssistant(provider=first_provider)

    first_assistant.process_message(
        "Meu nome é Lucas.",
        user_id="lucas",
    )

    first_assistant.session_manager.storage.close()

    second_provider = PersistentTestProvider()
    second_assistant = ElionAssistant(provider=second_provider)

    second_assistant.process_message(
        "Qual é meu nome?",
        user_id="lucas",
    )

    history = second_provider.conversations[0]

    assert len(history) == 3
    assert history[0]["content"] == "Meu nome é Lucas."
    assert history[1] == {
        "role": "assistant", "content": "Resposta: Meu nome é Lucas."
    }
    assert history[2]["content"] == "Qual é meu nome?"

    second_assistant.session_manager.storage.close()


class BlockingProvider(PersistentTestProvider):
    def __init__(self):
        super().__init__()
        self.entered = Event()
        self.release = Event()

    def generate_conversation(self, messages):
        if messages[-1]["content"] == "Primeira":
            self.entered.set()
            assert self.release.wait(timeout=5)
        return super().generate_conversation(messages)


@pytest.mark.parametrize("second_user", ["ana", "lucas"])
def test_sessoes_distintas_gravam_em_paralelo(tmp_path, second_user):
    storage = SQLiteConversationStorage(str(tmp_path / "elion.db"))
    with closing(SessionManager(storage=storage)) as manager:
        first_session = manager.get_or_create_main_session("lucas")
        second_session = manager.create_session(second_user)
        provider = BlockingProvider()
        assistant = ElionAssistant(provider=provider, session_manager=manager)

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(
                assistant.process_message, "Primeira", user_id="lucas"
            )
            try:
                assert provider.entered.wait(timeout=5)
                assert not storage._connection.in_transaction
                second = executor.submit(
                    assistant.process_message,
                    "Segunda",
                    user_id=second_user,
                    session_id=second_session.session_id,
                )
                assert second.result(timeout=5) == "Resposta: Segunda"
                assert not first.done()
                assert manager.get_history("lucas", first_session.session_id) == []
            finally:
                provider.release.set()
            assert first.result(timeout=5) == "Resposta: Primeira"

        assert provider.conversations == [
            [{"role": "user", "content": "Segunda"}],
            [{"role": "user", "content": "Primeira"}],
        ]
        for user_id, session, text in (
            ("lucas", first_session, "Primeira"),
            (second_user, second_session, "Segunda"),
        ):
            assert [
                (item.role, item.content)
                for item in manager.get_history(user_id, session.session_id)
            ] == [("user", text), ("assistant", f"Resposta: {text}")]


def test_segundo_turno_da_mesma_sessao_recebe_primeiro_par(tmp_path):
    waiting = Event()

    class ObservedLock:
        def __init__(self):
            self.lock = RLock()

        def __enter__(self):
            if not self.lock.acquire(blocking=False):
                waiting.set()
                self.lock.acquire()

        def __exit__(self, *exc_info):
            self.lock.release()

    storage = SQLiteConversationStorage(str(tmp_path / "elion.db"))
    with closing(SessionManager(storage=storage)) as manager:
        session = manager.get_or_create_main_session("lucas")
        turn_lock = ObservedLock()
        manager._turn_locks[("lucas", session.session_id)] = turn_lock
        provider = BlockingProvider()
        assistant = ElionAssistant(provider=provider, session_manager=manager)

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(
                assistant.process_message, "Primeira", user_id="lucas"
            )
            try:
                assert provider.entered.wait(timeout=5)
                second = executor.submit(
                    assistant.process_message,
                    "Segunda",
                    user_id="lucas",
                    session_id=session.session_id,
                )
                assert waiting.wait(timeout=5)
            finally:
                provider.release.set()

            assert first.result(timeout=5) == "Resposta: Primeira"
            assert second.result(timeout=5) == "Resposta: Segunda"

        assert provider.conversations[1] == [
            {"role": "user", "content": "Primeira"},
            {"role": "assistant", "content": "Resposta: Primeira"},
            {"role": "user", "content": "Segunda"},
        ]
        assert [
            (item.role, item.content)
            for item in manager.get_history("lucas", session.session_id)
        ] == [
            ("user", "Primeira"),
            ("assistant", "Resposta: Primeira"),
            ("user", "Segunda"),
            ("assistant", "Resposta: Segunda"),
        ]


def test_assistente_recusa_sessao_alheia_sem_chamar_provedor(tmp_path):
    storage = SQLiteConversationStorage(str(tmp_path / "elion.db"))
    with closing(SessionManager(storage=storage)) as manager:
        session = manager.get_or_create_main_session("lucas")
        provider = PersistentTestProvider()
        assistant = ElionAssistant(provider=provider, session_manager=manager)

        response = assistant.process_message(
            "Pergunta", user_id="ana", session_id=session.session_id
        )

        assert response == "Não foi possível acessar esta sessão de conversa."
        assert provider.conversations == []
        assert manager.get_history("lucas", session.session_id) == []
