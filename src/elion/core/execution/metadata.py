from dataclasses import dataclass


@dataclass
class ExecutionMetadata:
    """Metadados de uma execução de inteligência artificial."""

    provider_id: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost: float | None = None
    duration_ms: int | None = None
    status: str = "unknown"
