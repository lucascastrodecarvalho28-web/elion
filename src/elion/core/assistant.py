from elion.core.providers.base import BaseAIProvider
from elion.core.errors import (
    ProviderError,
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderResponseError,
)


class ElionAssistant:
    """Núcleo principal do assistente ELION."""

    MAX_MESSAGE_LENGTH = 4000

    def __init__(self, provider: BaseAIProvider | None = None):
        self.provider = provider
        self.last_provider_id: str | None = None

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

        try:
            self.last_provider_id = self.provider.provider_id
            return self.provider.generate_response(message)

        except ProviderAuthenticationError:
            return "Não foi possível autenticar com o provedor de IA."

        except ProviderConnectionError:
            return "Não foi possível conectar ao provedor de IA."

        except ProviderTimeoutError:
            return "O provedor de IA demorou demais para responder."

        except ProviderRateLimitError:
            return "O provedor de IA atingiu o limite de requisições. Tente novamente mais tarde."

        except ProviderResponseError:
            return "O provedor de IA retornou uma resposta inválida."

        except ProviderError:
            return "Ocorreu um erro ao processar sua solicitação com o provedor de IA."
   
    