from dataclasses import dataclass

from elion.core.task_interpreter import TaskInterpretation


@dataclass(frozen=True)
class ExecutionMetadata:
    """Metadados de uma execução de inteligência artificial."""

    provider_id: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost: float | None = None
    duration_ms: int | None = None
    status: str = "unknown"


@dataclass(frozen=True)
class AssistantResult:
    """Resposta e metadados associados a uma única requisição."""

    response: str
    execution_metadata: ExecutionMetadata | None = None
    task_interpretation: TaskInterpretation | None = None
    used_memory_ids: tuple[str, ...] = ()
