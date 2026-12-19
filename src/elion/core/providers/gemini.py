import os

import httpx

from google import genai
from google.genai import errors as genai_errors

from elion.core.errors import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderResponseError,
)
from elion.core.providers.base import BaseAIProvider, ProviderResult
from elion.core.usage.models import TokenUsage


class GeminiAIProvider(BaseAIProvider):
    """Provider de inteligência artificial usando a API Gemini."""

    provider_name = "gemini"
    model_name = "gemini-3.5-flash"

    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise ValueError(
                "A variável de ambiente GEMINI_API_KEY não foi configurada."
            )

        try:
            timeout_ms = int(os.getenv("GEMINI_TIMEOUT_MS", "60000"))
        except ValueError:
            raise ValueError(
                "GEMINI_TIMEOUT_MS precisa ser um número inteiro."
            ) from None

        if timeout_ms <= 0:
            raise ValueError(
                "GEMINI_TIMEOUT_MS precisa ser maior que zero."
            )

        self.timeout_ms = timeout_ms

        self.client = genai.Client(
            api_key=api_key,
            http_options=genai.types.HttpOptions(timeout=timeout_ms),
        )
        self.model_name = os.getenv("GEMINI_MODEL", type(self).model_name)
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

        contents = [
            {
                "role": "user" if message["role"] == "user" else "model",
                "parts": [{"text": message["content"]}],
            }
            for message in messages
        ]

        return self._generate(contents)

    def _generate(self, contents: list[dict]) -> ProviderResult:
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=contents,
            )

        except genai_errors.APIError as error:
            status = getattr(error, "code", None)

            if status in (401, 403):
                raise ProviderAuthenticationError(
                    "Falha de autenticação com o Gemini."
                ) from None

            if status == 429:
                raise ProviderRateLimitError(
                    "Limite de requisições do Gemini atingido."
                ) from None

            if status in (408, 504):
                raise ProviderTimeoutError(
                    "Tempo limite excedido ao consultar o Gemini."
                ) from None

            if isinstance(status, int) and status >= 500:
                raise ProviderConnectionError(
                    "O serviço Gemini está temporariamente indisponível."
                ) from None

            raise ProviderResponseError(
                "O Gemini retornou um erro na solicitação."
            ) from None

        except httpx.TimeoutException:
            raise ProviderTimeoutError(
                "Tempo limite excedido ao consultar o Gemini."
            ) from None

        except httpx.ConnectError:
            raise ProviderConnectionError(
                "Não foi possível conectar ao Gemini."
            ) from None

        except TimeoutError:
            raise ProviderTimeoutError(
                "Tempo limite excedido ao consultar o Gemini."
            ) from None

        except ConnectionError:
            raise ProviderConnectionError(
                "Não foi possível conectar ao Gemini."
            ) from None

        content = getattr(response, "text", None)

        if not isinstance(content, str) or not content.strip():
            raise ProviderResponseError(
                "O Gemini retornou uma resposta vazia ou inválida."
            )

        usage = getattr(response, "usage_metadata", None)

        if usage is not None:
            input_tokens = getattr(usage, "prompt_token_count", None)
            output_tokens = getattr(usage, "candidates_token_count", None)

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
