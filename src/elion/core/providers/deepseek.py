import os

from openai import (
    OpenAI,
    APIError,
    APIStatusError,
    AuthenticationError,
    APIConnectionError,
    APITimeoutError,
    RateLimitError,
)

from elion.core.errors import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderResponseError,
)

from elion.core.providers.base import (
    BaseAIProvider,
    ProviderResult,
    resolve_provider_timeout,
)
from elion.core.usage.models import TokenUsage


class DeepSeekAIProvider(BaseAIProvider):
    provider_name = "deepseek"
    model_name = "deepseek-v4-pro"

    """Provider de inteligência artificial usando a API DeepSeek."""


    def __init__(self, timeout_seconds: float | None = None):
        api_key = os.getenv("DEEPSEEK_API_KEY")

        if not api_key:
            raise ValueError(
                "A variável de ambiente DEEPSEEK_API_KEY não foi configurada."
            )

        self.timeout_seconds = resolve_provider_timeout(timeout_seconds)

        self.client = OpenAI(
            api_key=api_key,
            base_url="https://api.deepseek.com",
            timeout=self.timeout_seconds,
            max_retries=0,
        )

        self.model_name = os.getenv("DEEPSEEK_MODEL", type(self).model_name)
        self.model = self.model_name

    def generate_response(self, message: str) -> str:
        return self.generate_conversation([
            {"role": "user", "content": message}
        ])

    def generate_conversation(
        self,
        messages: list[dict[str, str]],
    ) -> str:
        return self.generate_conversation_result(messages).response

    def generate_conversation_result(
        self,
        messages: list[dict[str, str]],
    ) -> ProviderResult:
        if not isinstance(messages, list) or not messages:
            raise ValueError("O histórico não pode estar vazio.")

        for message in messages:
            if (
                not isinstance(message, dict)
                or message.get("role") not in {"user", "assistant"}
                or not isinstance(message.get("content"), str)
                or not message["content"].strip()
            ):
                raise ValueError("O histórico contém uma mensagem inválida.")

        if messages[-1]["role"] != "user":
            raise ValueError("A última mensagem precisa ser do usuário.")

        return self._generate(messages)

    def _generate(self, messages: list[dict[str, str]]) -> ProviderResult:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=1024,
                extra_body={
                    "thinking": {"type": "disabled"}
                },
            )

        except AuthenticationError:
            raise ProviderAuthenticationError(
                "Falha de autenticação com o DeepSeek."
            ) from None

        except RateLimitError:
            raise ProviderRateLimitError(
                "Limite de requisições do DeepSeek atingido."
            ) from None

        except APITimeoutError:
            raise ProviderTimeoutError(
                "Tempo limite excedido ao consultar o DeepSeek."
            ) from None

        except APIConnectionError:
            raise ProviderConnectionError(
                "Não foi possível conectar ao DeepSeek."
            ) from None

        except APIStatusError as error:
            status = getattr(error, "status_code", None)

            if status in (401, 403):
                raise ProviderAuthenticationError(
                    "Falha de autenticação com o DeepSeek."
                ) from None

            if status == 429:
                raise ProviderRateLimitError(
                    "Limite de requisições do DeepSeek atingido."
                ) from None

            if status in (408, 504):
                raise ProviderTimeoutError(
                    "Tempo limite excedido ao consultar o DeepSeek."
                ) from None

            if isinstance(status, int) and status >= 500:
                raise ProviderConnectionError(
                    "O serviço DeepSeek está temporariamente indisponível."
                ) from None

            raise ProviderResponseError(
                "O DeepSeek retornou um erro na solicitação."
            ) from None

        except APIError:
            raise ProviderResponseError(
                "O DeepSeek retornou um erro na solicitação."
            ) from None

        choices = getattr(response, "choices", None)

        if not choices:
            raise ProviderResponseError(
                "O DeepSeek retornou uma resposta sem opções."
            )

        response_message = getattr(choices[0], "message", None)
        content = getattr(response_message, "content", None)

        if not isinstance(content, str) or not content.strip():
            raise ProviderResponseError(
                "O DeepSeek retornou uma resposta vazia ou inválida."
            )

        usage = getattr(response, "usage", None)

        if usage is not None:
            input_tokens = getattr(usage, "prompt_tokens", None)
            output_tokens = getattr(usage, "completion_tokens", None)

            valid_input = (
                isinstance(input_tokens, int)
                and not isinstance(input_tokens, bool)
                and input_tokens >= 0
            )

            valid_output = (
                isinstance(output_tokens, int)
                and not isinstance(output_tokens, bool)
                and output_tokens >= 0
            )

            if valid_input and valid_output:
                token_usage = TokenUsage(
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                )
                return ProviderResult(content, token_usage)

        return ProviderResult(content)
