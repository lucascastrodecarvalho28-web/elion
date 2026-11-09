from dataclasses import dataclass
from datetime import datetime

from elion.core.routing.task_profile import VALID_CATEGORIES


VALIDATION_STATUSES = {
    "draft",
    "validated",
    "rejected",
}


@dataclass(frozen=True)
class ReliabilityEvaluation:
    """Resultado de uma avaliação de confiabilidade de um modelo."""

    provider_id: str
    model_version: str
    category: str
    metric_name: str
    score: float
    sample_count: int
    benchmark_id: str
    benchmark_version: str
    evaluated_at: datetime
    evidence_ref: str | None = None
    status: str = "draft"

    def __post_init__(self) -> None:
        text_fields = (
            "provider_id",
            "model_version",
            "metric_name",
            "benchmark_id",
            "benchmark_version",
        )

        for name in text_fields:
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} não pode ser vazio.")

        if not isinstance(self.category, str):
            raise TypeError("category precisa ser um texto.")

        if self.category not in VALID_CATEGORIES:
            raise ValueError("Categoria de avaliação inválida.")

        if isinstance(self.score, bool) or not isinstance(
            self.score, (int, float)
        ):
            raise TypeError("score precisa ser numérico.")

        if not 0 <= self.score <= 1:
            raise ValueError("score precisa estar entre 0 e 1.")

        if (
            isinstance(self.sample_count, bool)
            or not isinstance(self.sample_count, int)
        ):
            raise TypeError("sample_count precisa ser um inteiro.")

        if self.sample_count <= 0:
            raise ValueError("sample_count precisa ser positivo.")

        if not isinstance(self.evaluated_at, datetime):
            raise TypeError("evaluated_at precisa ser um datetime.")

        if (
            self.evaluated_at.tzinfo is None
            or self.evaluated_at.utcoffset() is None
        ):
            raise ValueError("evaluated_at precisa conter um fuso horário.")

        if self.evidence_ref is not None:
            if (
                not isinstance(self.evidence_ref, str)
                or not self.evidence_ref.strip()
            ):
                raise ValueError("evidence_ref precisa ser um texto válido.")

        if self.status not in VALIDATION_STATUSES:
            raise ValueError("Estado de validação inválido.")

        if self.status == "validated" and self.evidence_ref is None:
            raise ValueError(
                "Uma avaliação validada precisa de uma referência de evidência."
            )
