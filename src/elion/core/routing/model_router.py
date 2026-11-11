from elion.core.providers.base import BaseAIProvider
from elion.core.providers.catalog import ProviderCatalog
from elion.core.providers.availability import (
    AvailabilityRegistry,
    AvailabilityStatus,
)
from elion.core.providers.latency import LatencyRegistry
from elion.core.routing.scoring import ModelMetrics, ScoringWeights, score_models


from elion.core.usage.cost_calculator import calculate_cost

from elion.core.usage.models import TokenUsage
from elion.core.routing.task_profile import TaskProfile
from elion.core.routing.adaptive_policy import AdaptivePolicy

class ModelRouter:
    """Seleciona providers conforme as capacidades exigidas."""

    def __init__(
        self,
        providers: list[BaseAIProvider],
        catalog: ProviderCatalog,
        availability_registry: AvailabilityRegistry | None = None,
        latency_registry: LatencyRegistry | None = None,
    ) -> None:
        if not isinstance(providers, list):
            raise TypeError("providers precisa ser uma lista.")

        if not providers:
            raise ValueError("É necessário informar ao menos um provider.")

        if not isinstance(catalog, ProviderCatalog):
            raise TypeError("catalog precisa ser um ProviderCatalog.")

        for provider in providers:
            if not isinstance(provider, BaseAIProvider):
                raise TypeError(
                    "Todos os elementos precisam herdar de BaseAIProvider."
                )

        self._providers = tuple(providers)
        self._catalog = catalog
        self._availability_registry = availability_registry
        self._latency_registry = latency_registry

    def select(
        self,
        required_capabilities: list[str],
    ) -> BaseAIProvider:
        """Seleciona o primeiro provider com todas as capacidades."""

        if not isinstance(required_capabilities, list):
            raise TypeError("required_capabilities precisa ser uma lista.")

        valid_capabilities = {
            "streaming",
            "tools",
            "vision",
            "audio_input",
            "audio_output",
            "structured_output",
        }

        for capability in required_capabilities:
            if capability not in valid_capabilities:
                raise ValueError(
                    f"Capacidade desconhecida: {capability}"
                )

        for provider in self._providers:
            if self._availability_registry is not None:
                status = self._availability_registry.get_status(
                    provider.provider_id
                )
                if status is not AvailabilityStatus.AVAILABLE:
                    continue

            entry = self._catalog.describe(provider)

            if all(
                getattr(entry.capabilities, capability) is True
                for capability in required_capabilities
            ):
                return provider

        raise LookupError(
            "Nenhum provider disponível atende às capacidades solicitadas."
        )

    def select_by_cost(
        self,
        required_capabilities: list[str],
        estimated_usage,
    ) -> BaseAIProvider:
        """Seleciona o provider compatível de menor custo estimado."""

        from elion.core.usage.cost_calculator import calculate_cost
        from elion.core.usage.models import TokenUsage

        if not isinstance(estimated_usage, TokenUsage):
            raise TypeError("estimated_usage precisa ser um TokenUsage.")

        valid_capabilities = {
            "streaming",
            "tools",
            "vision",
            "audio_input",
            "audio_output",
            "structured_output",
        }

        for capability in required_capabilities:
            if capability not in valid_capabilities:
                raise ValueError(f"Capacidade desconhecida: {capability}")

        candidates = []

        for provider in self._providers:
            if self._availability_registry is not None:
                status = self._availability_registry.get_status(
                    provider.provider_id
                )
                if status is not AvailabilityStatus.AVAILABLE:
                    continue

            entry = self._catalog.describe(provider)

            if not all(
                getattr(entry.capabilities, capability) is True
                for capability in required_capabilities
            ):
                continue

            if entry.pricing is None:
                raise LookupError(
                    "Não é possível comparar custos: "
                    f"o preço de {provider.provider_id} não está cadastrado."
                )

            cost = calculate_cost(estimated_usage, entry.pricing)
            candidates.append((cost, provider))

        if not candidates:
            raise LookupError(
                "Nenhum provider compatível possui preço cadastrado."
            )

        return min(candidates, key=lambda candidate: candidate[0])[1]

    def select_by_latency(
        self,
        required_capabilities: list[str],
    ) -> BaseAIProvider:
        """Seleciona o provider compatível de menor latência média."""

        if not isinstance(required_capabilities, list):
            raise TypeError("required_capabilities precisa ser uma lista.")

        valid_capabilities = {
            "streaming",
            "tools",
            "vision",
            "audio_input",
            "audio_output",
            "structured_output",
        }

        for capability in required_capabilities:
            if capability not in valid_capabilities:
                raise ValueError(f"Capacidade desconhecida: {capability}")

        if self._latency_registry is None:
            raise LookupError("Registro de latência não foi configurado.")

        candidates = []

        for provider in self._providers:
            if self._availability_registry is not None:
                status = self._availability_registry.get_status(
                    provider.provider_id
                )
                if status is not AvailabilityStatus.AVAILABLE:
                    continue

            entry = self._catalog.describe(provider)

            if not all(
                getattr(entry.capabilities, capability) is True
                for capability in required_capabilities
            ):
                continue

            average = self._latency_registry.get_average(
                provider.provider_id
            )

            if average is not None:
                candidates.append((average, provider))

        if not candidates:
            raise LookupError(
                "Nenhum provider compatível possui medições de latência."
            )

        return min(candidates, key=lambda candidate: candidate[0])[1]


    def select_by_score(
        self,
        required_capabilities: list[str],
        estimated_usage: TokenUsage,
        weights: ScoringWeights | None = None,
    ) -> BaseAIProvider:
        """Seleciona o provider com a melhor pontuação ponderada."""

        if not isinstance(required_capabilities, list):
            raise TypeError("required_capabilities precisa ser uma lista.")

        if not isinstance(estimated_usage, TokenUsage):
            raise TypeError("estimated_usage precisa ser um TokenUsage.")

        if weights is None:
            weights = ScoringWeights()

        if not isinstance(weights, ScoringWeights):
            raise TypeError("weights precisa ser um ScoringWeights.")

        # Valida os pesos antes de procurar candidatos.
        score_models(
            [ModelMetrics("__validation__", cost=1.0, latency_ms=1.0)],
            weights,
        )

        valid_capabilities = {
            "streaming",
            "tools",
            "vision",
            "audio_input",
            "audio_output",
            "structured_output",
        }

        for capability in required_capabilities:
            if capability not in valid_capabilities:
                raise ValueError(f"Capacidade desconhecida: {capability}")

        candidates = []
        providers_by_id = {}

        for provider in self._providers:
            provider_id = provider.provider_id

            if self._availability_registry is not None:
                status = self._availability_registry.get_status(provider_id)
                if status is not AvailabilityStatus.AVAILABLE:
                    continue

            if not all(
                getattr(provider.capabilities, capability, False)
                for capability in required_capabilities
            ):
                continue

            entry = self._catalog.describe(provider)

            cost = None
            latency_ms = None

            if weights.cost > 0:
                if entry.pricing is None:
                    continue

                cost = calculate_cost(estimated_usage, entry.pricing)

            if weights.latency > 0:
                if self._latency_registry is None:
                    continue

                latency_ms = self._latency_registry.get_average(provider_id)

                if latency_ms is None:
                    continue

            candidates.append(
                ModelMetrics(
                    provider_id=provider_id,
                    cost=cost,
                    latency_ms=latency_ms,
                )
            )
            providers_by_id[provider_id] = provider

        if not candidates:
            raise LookupError(
                "Nenhum provider compatível possui todas as métricas necessárias."
            )

        ranked = score_models(candidates, weights)

        return providers_by_id[ranked[0].provider_id]

    def select_adaptive(
        self,
        required_capabilities: list[str],
        estimated_usage: TokenUsage,
        strategy: str = "balanced",
        weights: ScoringWeights | None = None,
    ) -> BaseAIProvider:
        """Seleciona uma estratégia de roteamento conforme a prioridade."""

        if not isinstance(strategy, str):
            raise TypeError("strategy precisa ser um texto.")

        if strategy == "economy":
            return self.select_by_cost(
                required_capabilities=required_capabilities,
                estimated_usage=estimated_usage,
            )

        if strategy == "speed":
            return self.select_by_latency(
                required_capabilities=required_capabilities,
            )

        if strategy == "balanced":
            return self.select_by_score(
                required_capabilities=required_capabilities,
                estimated_usage=estimated_usage,
                weights=weights,
            )

        raise ValueError(
            "Estratégia desconhecida. Utilize economy, speed ou balanced."
        )

    def select_candidates_for_task(
        self,
        profile: TaskProfile,
    ) -> tuple[BaseAIProvider, ...]:
        """Retorna os providers elegíveis conforme o perfil da tarefa."""

        if not isinstance(profile, TaskProfile):
            raise TypeError("profile precisa ser um TaskProfile.")

        candidates = []

        for provider in self._providers:
            if self._availability_registry is not None:
                status = self._availability_registry.get_status(
                    provider.provider_id
                )
                if status is not AvailabilityStatus.AVAILABLE:
                    continue

            entry = self._catalog.describe(provider)

            if not all(
                getattr(entry.capabilities, capability) is True
                for capability in profile.required_capabilities
            ):
                continue

            if profile.budget_limit is not None:
                # Sem preço cadastrado, não é possível garantir o orçamento.
                if entry.pricing is None:
                    continue

                estimated_cost = calculate_cost(
                    profile.estimated_usage,
                    entry.pricing,
                )

                if estimated_cost > profile.budget_limit:
                    continue

            candidates.append(provider)

        if not candidates:
            raise LookupError(
                "Nenhum provider atende aos requisitos e restrições da tarefa."
            )

        return tuple(candidates)

    def select_for_task(self, profile: TaskProfile) -> BaseAIProvider:
        """Seleciona um provider conforme o perfil e as métricas disponíveis."""

        candidates = self.select_candidates_for_task(profile)
        strategy = AdaptivePolicy().select_strategy(profile)

        candidates_with_metrics = []

        for provider in candidates:
            entry = self._catalog.describe(provider)

            if strategy in {"economy", "balanced"} and entry.pricing is None:
                continue

            if strategy in {"speed", "balanced"}:
                if self._latency_registry is None:
                    continue

                if self._latency_registry.get_average(provider.provider_id) is None:
                    continue

            candidates_with_metrics.append(provider)

        # Sem métricas completas, não inventa pontuações:
        # utiliza o primeiro provider elegível pela ordem cadastrada.
        if not candidates_with_metrics:
            return candidates[0]

        filtered_router = ModelRouter(
            providers=candidates_with_metrics,
            catalog=self._catalog,
            availability_registry=self._availability_registry,
            latency_registry=self._latency_registry,
        )

        return filtered_router.select_adaptive(
            required_capabilities=list(profile.required_capabilities),
            estimated_usage=profile.estimated_usage,
            strategy=strategy,
        )
