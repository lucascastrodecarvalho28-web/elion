import os

from openai import OpenAI

from elion.core.providers.base import BaseAIProvider
from elion.core.usage.cost_calculator import TokenUsage


class DeepSeekAIProvider(BaseAIProvider):
    """Provider de inteligência artificial usando a API DeepSeek."""

    def __init__(self):
        api_key = os.getenv("DEEPSEEK_API_KEY")

        if not api_key:
            raise ValueError(
                "A variável de ambiente DEEPSEEK_API_KEY não foi configurada."
            )

        self.client = OpenAI(
            api_key=api_key,
            base_url="https://api.deepseek.com",
            timeout=30.0,
            max_retries=0,
        )

        self.model = "deepseek-v4-pro"
        self.last_usage = None

    def generate_response(self, message: str) -> str:
        self.last_usage = None

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "user", "content": message}
            ],
            max_tokens=1024,
            extra_body={
                "thinking": {"type": "disabled"}
            },
        )

        if response.usage:
            self.last_usage = TokenUsage(
                input_tokens=response.usage.prompt_tokens,
                output_tokens=response.usage.completion_tokens,
            )

        content = response.choices[0].message.content

        return content or "O modelo não retornou uma resposta."
