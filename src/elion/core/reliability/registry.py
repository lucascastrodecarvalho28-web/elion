from dataclasses import replace
from datetime import datetime

from elion.core.reliability.models import (
    VALIDATION_STATUSES,
    ReliabilityEvaluation,
)


class ReliabilityRegistry:
    """Armazena avaliações e seu histórico de revisão."""

    def __init__(self) -> None:
        self._evaluations: list[ReliabilityEvaluation] = []

    def register(self, evaluation: ReliabilityEvaluation) -> None:
        """Registra avaliações preliminares ou rejeitadas."""

        if not isinstance(evaluation, ReliabilityEvaluation):
            raise TypeError(
                "evaluation precisa ser uma ReliabilityEvaluation."
            )

        if evaluation.status == "validated":
            raise ValueError(
                "Avaliações validadas devem passar pelo método validate()."
            )

        if evaluation in self._evaluations:
            raise ValueError("Esta avaliação já foi registrada.")

        self._evaluations.append(evaluation)

    def validate(
        self,
        evaluation: ReliabilityEvaluation,
        reviewer_id: str,
        review_ref: str,
        reviewed_at: datetime,
    ) -> ReliabilityEvaluation:
        """Cria uma versão validada a partir de uma avaliação draft."""

        if evaluation not in self._evaluations:
            raise ValueError("A avaliação precisa estar registrada.")

        if evaluation.status != "draft":
            raise ValueError("Somente avaliações draft podem ser validadas.")

        if any(
            item.status == "validated"
            and item.provider_id == evaluation.provider_id
            and item.model_version == evaluation.model_version
            and item.category == evaluation.category
            and item.metric_name == evaluation.metric_name
            and item.benchmark_id == evaluation.benchmark_id
            and item.benchmark_version == evaluation.benchmark_version
            and item.evaluated_at == evaluation.evaluated_at
            and item.score == evaluation.score
            and item.sample_count == evaluation.sample_count
            for item in self._evaluations
        ):
            raise ValueError("Esta avaliação já possui uma versão validada.")

        validated = replace(
            evaluation,
            status="validated",
            reviewed_by=reviewer_id,
            review_ref=review_ref,
            reviewed_at=reviewed_at,
        )

        self._evaluations.append(validated)
        return validated

    def get_all(self) -> tuple[ReliabilityEvaluation, ...]:
        """Retorna todo o histórico de avaliações e revisões."""

        return tuple(self._evaluations)

    def get_latest(
        self,
        provider_id: str,
        model_version: str,
        category: str,
        metric_name: str,
        benchmark_id: str,
        benchmark_version: str,
        status: str = "validated",
    ) -> ReliabilityEvaluation | None:
        """Consulta a avaliação mais recente com critérios comparáveis."""

        if status not in VALIDATION_STATUSES:
            raise ValueError("Estado de validação inválido.")

        criteria = {
            "provider_id": provider_id,
            "model_version": model_version,
            "category": category,
            "metric_name": metric_name,
            "benchmark_id": benchmark_id,
            "benchmark_version": benchmark_version,
            "status": status,
        }

        for name, value in criteria.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} não pode ser vazio.")

        matching = [
            item
            for item in self._evaluations
            if all(
                getattr(item, name) == value
                for name, value in criteria.items()
            )
        ]

        if not matching:
            return None

        return max(
            matching,
            key=lambda item: item.evaluated_at,
        )
