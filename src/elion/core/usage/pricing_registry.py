from elion.core.usage.cost_calculator import calculate_cost
from elion.core.usage.models import ProviderPricing, TokenUsage


class PricingRegistry:
    """Catálogo central de preços dos modelos de IA."""

    def __init__(self):
        self._prices: dict[str, ProviderPricing] = {}

    def register(self, provider_id: str, pricing: ProviderPricing) -> None:
        """Cadastra ou atualiza o preço de um modelo."""
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("O identificador do provider não pode ser vazio.")

        if not isinstance(pricing, ProviderPricing):
            raise TypeError("pricing precisa ser um ProviderPricing.")

        self._prices[provider_id] = pricing

    def get(self, provider_id: str) -> ProviderPricing | None:
        """Consulta o preço cadastrado para um modelo."""
        return self._prices.get(provider_id)

    def calculate(self, provider_id: str, usage: TokenUsage) -> float | None:
        """Calcula o custo ou retorna None quando não há preço cadastrado."""
        pricing = self.get(provider_id)

        if pricing is None:
            return None

        return calculate_cost(usage, pricing)
