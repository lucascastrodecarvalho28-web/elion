from dataclasses import dataclass

from elion.core.memory.candidates import MemoryCandidate
from elion.core.memory.enums import (
    CandidateDisposition,
    PromotionDecision,
    SensitivityLevel,
)


@dataclass(frozen=True)
class MemoryPromotionPolicy:
    """Política conservadora de promoção da Memória Global."""

    automatic_promotion_enabled: bool = False


@dataclass(frozen=True)
class MemoryGovernanceResult:
    """Resultado imutável da avaliação de governança."""

    decision: PromotionDecision
    reasons: tuple[str, ...]


class MemoryGovernance:
    """Avalia candidatos sem executar persistência ou conceder autorização."""

    def __init__(
        self,
        policy: MemoryPromotionPolicy | None = None,
    ):
        self.policy = policy or MemoryPromotionPolicy()

    def evaluate(
        self,
        candidate: MemoryCandidate,
    ) -> MemoryGovernanceResult:
        if not isinstance(candidate, MemoryCandidate):
            raise TypeError("candidate precisa ser MemoryCandidate.")

        if candidate.sensitivity == SensitivityLevel.CREDENTIALS:
            return MemoryGovernanceResult(
                PromotionDecision.REJECTED,
                ("Credenciais não podem ser armazenadas.",),
            )

        if candidate.disposition == CandidateDisposition.DISCARDED:
            return MemoryGovernanceResult(
                PromotionDecision.REJECTED,
                ("O candidato já foi descartado.",),
            )

        if (
            candidate.disposition == CandidateDisposition.TEMPORARY_CONTEXT
            or candidate.promotion_decision == PromotionDecision.TEMPORARY_ONLY
        ):
            return MemoryGovernanceResult(
                PromotionDecision.TEMPORARY_ONLY,
                ("Informação destinada apenas ao contexto temporário.",),
            )

        if candidate.promotion_decision == PromotionDecision.REJECTED:
            return MemoryGovernanceResult(
                PromotionDecision.REJECTED,
                ("O candidato já possui decisão de rejeição.",),
            )

        reasons = [
            "A promoção automática não está disponível na governança v0.1."
        ]

        if candidate.nature.value == "inferred":
            reasons.append("Informações inferidas exigem confirmação explícita.")

        if candidate.sensitivity in {
            SensitivityLevel.PERSONAL,
            SensitivityLevel.SENSITIVE,
        }:
            reasons.append("A classificação da informação exige confirmação.")

        return MemoryGovernanceResult(
            PromotionDecision.CONFIRMATION_REQUIRED,
            tuple(reasons),
        )
