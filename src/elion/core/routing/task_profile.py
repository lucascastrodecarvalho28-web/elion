from dataclasses import dataclass, field
from math import isfinite

from elion.core.usage.models import TokenUsage


VALID_COMPLEXITIES = {"simple", "moderate", "complex"}
VALID_URGENCIES = {"low", "normal", "high"}

VALID_CATEGORIES = {
    "general_qa",
    "reasoning",
    "coding",
    "research",
    "instruction_following",
}

VALID_CAPABILITIES = {
    "streaming",
    "tools",
    "vision",
    "audio_input",
    "audio_output",
    "structured_output",
}


@dataclass(frozen=True)
class TaskProfile:
    """Descreve as necessidades e restrições de uma tarefa."""

    complexity: str = "moderate"
    urgency: str = "normal"
    budget_limit: float | None = None
    required_capabilities: tuple[str, ...] = ()
    estimated_usage: TokenUsage = field(default_factory=lambda: TokenUsage(0, 0))
    category: str = "general_qa"

    def __post_init__(self):
        if self.complexity not in VALID_COMPLEXITIES:
            raise ValueError("Complexidade inválida.")

        if self.urgency not in VALID_URGENCIES:
            raise ValueError("Urgência inválida.")

        if not isinstance(self.category, str):
            raise TypeError("A categoria precisa ser um texto.")

        if self.category not in VALID_CATEGORIES:
            raise ValueError("Categoria inválida.")

        if self.budget_limit is not None:
            if isinstance(self.budget_limit, bool):
                raise TypeError("O orçamento precisa ser numérico.")

            if not isinstance(self.budget_limit, (int, float)):
                raise TypeError("O orçamento precisa ser numérico.")

            if not isfinite(self.budget_limit) or self.budget_limit < 0:
                raise ValueError("O orçamento precisa ser finito e não negativo.")

        if not isinstance(self.required_capabilities, (tuple, list)):
            raise TypeError("As capacidades precisam ser uma lista ou tupla.")

        capabilities = tuple(self.required_capabilities)

        if len(capabilities) != len(set(capabilities)):
            raise ValueError("Existem capacidades duplicadas.")

        for capability in capabilities:
            if capability not in VALID_CAPABILITIES:
                raise ValueError(f"Capacidade desconhecida: {capability}")

        object.__setattr__(self, "required_capabilities", capabilities)

        if not isinstance(self.estimated_usage, TokenUsage):
            raise TypeError("estimated_usage precisa ser um TokenUsage.")

        for value in (
            self.estimated_usage.input_tokens,
            self.estimated_usage.output_tokens,
        ):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError("Os tokens precisam ser números inteiros.")

            if value < 0:
                raise ValueError("A quantidade de tokens não pode ser negativa.")
