import os

from elion.core.usage.cost_calculator import calculate_cost
from elion.core.usage.models import ProviderPricing, TokenUsage

INPUT_PRICE_ENV = "ELION_AI_INPUT_PRICE_PER_MILLION"
OUTPUT_PRICE_ENV = "ELION_AI_OUTPUT_PRICE_PER_MILLION"


class PricingRegistry:
    """Catálogo central de preços dos modelos de IA."""

    def __init__(self):
        self._prices: dict[str, ProviderPricing] = {}

    @staticmethod
    def _validate_provider_id(provider_id: str) -> None:
        if not isinstance(provider_id, str):
            raise TypeError("provider_id precisa ser um texto.")

        if not provider_id.strip():
            raise ValueError("provider_id não pode ser vazio.")

    def register(self, provider_id: str, pricing: ProviderPricing) -> None:
        """Cadastra ou atualiza o preço de um modelo."""
        self._validate_provider_id(provider_id)

        if not isinstance(pricing, ProviderPricing):
            raise TypeError("pricing precisa ser um ProviderPricing.")

        self._prices[provider_id.strip()] = pricing

    def get(self, provider_id: str) -> ProviderPricing | None:
        """Consulta o preço cadastrado para um modelo."""
        self._validate_provider_id(provider_id)

        return self._prices.get(provider_id.strip())

    def calculate(self, provider_id: str, usage: TokenUsage) -> float | None:
        """Calcula o custo ou retorna None quando não há preço cadastrado."""
        pricing = self.get(provider_id)

        if pricing is None:
            return None

        return calculate_cost(usage, pricing)


def create_env_pricing_registry(provider_id: str) -> PricingRegistry | None:
    """Registra o preço opcional do provedor real lido do ambiente."""
    input_raw = os.getenv(INPUT_PRICE_ENV)
    output_raw = os.getenv(OUTPUT_PRICE_ENV)
    input_set = input_raw is not None and bool(input_raw.strip())
    output_set = output_raw is not None and bool(output_raw.strip())

    if not input_set and not output_set:
        return None

    if input_set != output_set:
        raise ValueError(
            f"Configure {INPUT_PRICE_ENV} e {OUTPUT_PRICE_ENV} juntas."
        )

    try:
        pricing = ProviderPricing(
            float(input_raw.strip()),
            float(output_raw.strip()),
        )
    except ValueError:
        raise ValueError(
            f"{INPUT_PRICE_ENV} e {OUTPUT_PRICE_ENV} precisam ser números."
        ) from None

    try:
        calculate_cost(TokenUsage(1, 1), pricing)
    except (TypeError, ValueError):
        raise ValueError(
            f"{INPUT_PRICE_ENV} e {OUTPUT_PRICE_ENV} precisam ser finitos e não negativos."
        ) from None

    registry = PricingRegistry()
    registry.register(provider_id, pricing)
    return registry
