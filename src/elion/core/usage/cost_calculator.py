from math import isfinite

from elion.core.usage.models import TokenUsage, ProviderPricing


def calculate_cost(
    usage: TokenUsage,
    pricing: ProviderPricing,
) -> float:
    for tokens in (usage.input_tokens, usage.output_tokens):
        if isinstance(tokens, bool) or not isinstance(tokens, int):
            raise TypeError("Os tokens precisam ser números inteiros.")

        if tokens < 0:
            raise ValueError(
                "A quantidade de tokens não pode ser negativa."
            )

    if isinstance(
        pricing.input_price_per_million, bool
    ) or not isinstance(pricing.input_price_per_million, (int, float)):
        raise TypeError("Os preços precisam ser números.")

    if not isfinite(pricing.input_price_per_million):
        raise ValueError("O preço de entrada precisa ser finito.")

    if pricing.input_price_per_million < 0:
        raise ValueError("O preço de entrada não pode ser negativo.")

    if isinstance(
        pricing.output_price_per_million, bool
    ) or not isinstance(pricing.output_price_per_million, (int, float)):
        raise TypeError("Os preços precisam ser números.")

    if not isfinite(pricing.output_price_per_million):
        raise ValueError("O preço de saída precisa ser finito.")

    if pricing.output_price_per_million < 0:
        raise ValueError("O preço de saída não pode ser negativo.")

    input_cost = (
        usage.input_tokens / 1_000_000
    ) * pricing.input_price_per_million

    output_cost = (
        usage.output_tokens / 1_000_000
    ) * pricing.output_price_per_million

    return input_cost + output_cost