from elion.core.assistant import ElionAssistant
from elion.core.providers.base import BaseAIProvider


class MemoryTestProvider(BaseAIProvider):
    provider_name = "memory-test"
    model_name = "test-model"

    def __init__(self):
        self.conversations = []
        self.fail = False

    def generate_response(self, message):
        return f"Resposta: {message}"

    def generate_conversation(self, messages):
        self.conversations.append(list(messages))

        if self.fail:
            return ""

        return f"Resposta: {messages[-1]['content']}"


def test_assistant_preserves_conversation_history():
    provider = MemoryTestProvider()
    assistant = ElionAssistant(provider=provider)

    assistant.process_message("Meu nome é Lucas.")
    assistant.process_message("Qual é meu nome?")

    second_conversation = provider.conversations[1]

    assert len(second_conversation) == 3
    assert second_conversation[0]["content"] == "Meu nome é Lucas."
    assert second_conversation[1]["role"] == "assistant"
    assert second_conversation[2]["content"] == "Qual é meu nome?"


def test_assistant_isolates_users():
    provider = MemoryTestProvider()
    assistant = ElionAssistant(provider=provider)

    assistant.process_message("Meu nome é Lucas.", user_id="usuario-1")
    assistant.process_message("Meu nome é Pedro.", user_id="usuario-2")
    assistant.process_message("O que eu disse?", user_id="usuario-1")

    third_conversation = provider.conversations[2]

    assert len(third_conversation) == 3
    assert third_conversation[0]["content"] == "Meu nome é Lucas."
    assert all(
        message["content"] != "Meu nome é Pedro."
        for message in third_conversation
    )


def test_failed_response_is_not_saved_in_history():
    provider = MemoryTestProvider()
    assistant = ElionAssistant(provider=provider)

    assistant.process_message("Primeira mensagem.")

    provider.fail = True
    assistant.process_message("Mensagem que falhou.")

    session = assistant.session_manager.get_or_create_main_session(
        "local-user"
    )

    history = assistant.session_manager.get_history(
        "local-user",
        session.session_id,
    )

    assert len(history) == 2
    assert history[0].content == "Primeira mensagem."
    assert history[1].role == "assistant"
