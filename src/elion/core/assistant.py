
from elion.core.providers.base import BaseAIProvider


class ElionAssistant:
    """Núcleo principal do assistente ELION."""

    def __init__(self, provider: BaseAIProvider | None = None):
        self.provider = provider

    def process_message(self, message: str) -> str:
        if not isinstance(message, str):
            return "Erro: a mensagem precisa ser um texto."

        message = message.strip()

        if not message:
            return "Por favor, envie uma mensagem."

        if self.provider is None:
            return f"Recebi sua mensagem: {message}"

        return self.provider.generate_response(message)


if __name__ == "__main__":
    assistant = ElionAssistant()

    resposta = assistant.process_message("Olá, ELION!")

    print(resposta)

def test_assistant_com_provedor():
    provider = MockAIProvider()
    assistant = ElionAssistant(provider=provider)

    resposta = assistant.process_message("Olá, ELION!")

    assert resposta == "Resposta simulada: Olá, ELION!"

