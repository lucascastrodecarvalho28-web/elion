from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class ScoringWeights:
    """Pesos configuráveis para os critérios de seleção."""

    cost: float = 0.5
    latency: float = 0.5

    def __post_init__(self):
        for name, value in (
            ("cost", self.cost),
            ("latency", self.latency),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"O peso {name} precisa ser numérico.")

            if not isfinite(value) or value < 0:
                raise ValueError(f"O peso {name} precisa ser finito e não negativo.")

        if self.cost + self.latency <= 0:
            raise ValueError("A soma dos pesos precisa ser maior que zero.")


@dataclass(frozen=True)
class ModelMetrics:
    """Métricas conhecidas de um provider."""

    provider_id: str
    cost: float | None
    latency_ms: float | None

    def __post_init__(self):
        if not isinstance(self.provider_id, str):
            raise TypeError("provider_id precisa ser um texto.")

        if not self.provider_id.strip():
            raise ValueError("provider_id não pode ser vazio.")

        for name, value in (
            ("cost", self.cost),
            ("latency_ms", self.latency_ms),
        ):
            if value is None:
                continue

            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{name} precisa ser numérico.")

            if not isfinite(value) or value < 0:
                raise ValueError(f"{name} precisa ser finito e não negativo.")


@dataclass(frozen=True)
class ScoredModel:
    """Resultado da avaliação de um provider."""

    provider_id: str
    score: float


def score_models(
    models: list[ModelMetrics],
    weights: ScoringWeights = ScoringWeights(),
) -> list[ScoredModel]:
    """Ordena providers pela pontuação ponderada."""

    if not isinstance(models, list):
        raise TypeError("models precisa ser uma lista.")

    if not models:
        raise ValueError("É necessário informar ao menos um modelo.")

    if not isinstance(weights, ScoringWeights):
        raise TypeError("weights precisa ser ScoringWeights.")

    identifiers = [model.provider_id for model in models]

    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Existem identificadores de providers duplicados.")

    active_criteria = []

    if weights.cost > 0:
        active_criteria.append("cost")

    if weights.latency > 0:
        active_criteria.append("latency_ms")

    for model in models:
        for criterion in active_criteria:
            if getattr(model, criterion) is None:
                raise ValueError(
                    f"O provider {model.provider_id} não possui "
                    f"a métrica obrigatória {criterion}."
                )

    normalized = {}

    for criterion in active_criteria:
        values = [getattr(model, criterion) for model in models]
        minimum = min(values)
        maximum = max(values)

        if maximum == minimum:
            normalized[criterion] = {
                model.provider_id: 1.0 for model in models
            }
        else:
            normalized[criterion] = {
                model.provider_id: (
                    1.0 - (getattr(model, criterion) - minimum)
                    / (maximum - minimum)
                )
                for model in models
            }

    total_weight = weights.cost + weights.latency
    results = []

    for model in models:
        score = 0.0

        if weights.cost > 0:
            score += (
                normalized["cost"][model.provider_id]
                * weights.cost
            )

        if weights.latency > 0:
            score += (
                normalized["latency_ms"][model.provider_id]
                * weights.latency
            )

        results.append(
            ScoredModel(
                provider_id=model.provider_id,
                score=score / total_weight,
            )
        )

    return sorted(
        results,
        key=lambda item: (-item.score, item.provider_id),
    )
