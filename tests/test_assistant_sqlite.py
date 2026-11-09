from elion.core.assistant import ElionAssistant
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
    assert history[1]["role"] == "assistant"
    assert history[2]["content"] == "Qual é meu nome?"

    second_assistant.session_manager.storage.close()
