from dataclasses import dataclass


@dataclass
class TokenUsage:
    input_tokens: int
    output_tokens: int


@dataclass
class ProviderPricing:
    input_price_per_million: float
    output_price_per_million: float
