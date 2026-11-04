import os

from openai import OpenAI

from elion.core.providers.base import BaseAIProvider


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

    def generate_response(self, message: str) -> str:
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

        content = response.choices[0].message.content

        return content or "O modelo não retornou uma resposta."