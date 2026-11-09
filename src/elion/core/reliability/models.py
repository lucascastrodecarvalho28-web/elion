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
    reviewed_by: str | None = None
    review_ref: str | None = None
    reviewed_at: datetime | None = None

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

        self._validate_datetime(self.evaluated_at, "evaluated_at")

        if self.evidence_ref is not None:
            self._validate_text(self.evidence_ref, "evidence_ref")

        if self.status not in VALIDATION_STATUSES:
            raise ValueError("Estado de validação inválido.")

        review_fields = (
            self.reviewed_by,
            self.review_ref,
            self.reviewed_at,
        )

        if self.status == "validated":
            if any(value is None for value in review_fields):
                raise ValueError(
                    "Uma avaliação validada precisa dos dados da revisão."
                )

            self._validate_text(self.reviewed_by, "reviewed_by")
            self._validate_text(self.review_ref, "review_ref")
            self._validate_datetime(self.reviewed_at, "reviewed_at")

            if self.evidence_ref is None:
                raise ValueError(
                    "Uma avaliação validada precisa de uma evidência."
                )
        elif any(value is not None for value in review_fields):
            raise ValueError(
                "Dados de revisão só podem existir em avaliações validadas."
            )

    @staticmethod
    def _validate_text(value: str, name: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} precisa ser um texto válido.")

    @staticmethod
    def _validate_datetime(value: datetime, name: str) -> None:
        if not isinstance(value, datetime):
            raise TypeError(f"{name} precisa ser um datetime.")

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{name} precisa conter um fuso horário.")
