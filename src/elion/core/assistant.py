from elion.core.providers.base import BaseAIProvider


class ElionAssistant:
    """Núcleo principal do assistente ELION."""

    MAX_MESSAGE_LENGTH = 4000

    def __init__(self, provider: BaseAIProvider | None = None):
        self.provider = provider

    def process_message(self, message: str) -> str:
        if not isinstance(message, str):
            return "Erro: a mensagem precisa ser um texto."

        message = message.strip()

        if not message:
            return "Por favor, envie uma mensagem."

        if len(message) > self.MAX_MESSAGE_LENGTH:
            return "Sua mensagem ultrapassou o limite de 4.000 caracteres."

        if self.provider is None:
            return f"Recebi sua mensagem: {message}"

        return self.provider.generate_response(message)
   
    