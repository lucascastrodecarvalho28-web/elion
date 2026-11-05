from dataclasses import dataclass


@dataclass
class TokenUsage:
    input_tokens: int
    output_tokens: int


@dataclass
class ProviderPricing:
    input_price_per_million: float
    output_price_per_million: float


def calculate_cost(
    usage: TokenUsage,
    pricing: ProviderPricing,
) -> float:
    if usage.input_tokens < 0 or usage.output_tokens < 0:
        raise ValueError("A quantidade de tokens não pode ser negativa.")

    if pricing.input_price_per_million < 0:
        raise ValueError("O preço de entrada não pode ser negativo.")

    if pricing.output_price_per_million < 0:
        raise ValueError("O preço de saída não pode ser negativo.")

    input_cost = (
        usage.input_tokens / 1_000_000
    ) * pricing.input_price_per_million

    output_cost = (
        usage.output_tokens / 1_000_000
    ) * pricing.output_price_per_million

    return input_cost + output_cost