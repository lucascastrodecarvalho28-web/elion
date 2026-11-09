from elion.core.reliability.models import (
    VALIDATION_STATUSES,
    ReliabilityEvaluation,
)


class ReliabilityRegistry:
    """Armazena e consulta o histórico de avaliações dos modelos."""

    def __init__(self) -> None:
        self._evaluations: list[ReliabilityEvaluation] = []

    def register(self, evaluation: ReliabilityEvaluation) -> None:
        """Adiciona uma avaliação sem apagar o histórico anterior."""

        if not isinstance(evaluation, ReliabilityEvaluation):
            raise TypeError(
                "evaluation precisa ser uma ReliabilityEvaluation."
            )

        if evaluation in self._evaluations:
            raise ValueError("Esta avaliação já foi registrada.")

        self._evaluations.append(evaluation)

    def get_all(self) -> tuple[ReliabilityEvaluation, ...]:
        """Retorna todas as avaliações, independentemente do estado."""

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

        return max(matching, key=lambda item: item.evaluated_at)
