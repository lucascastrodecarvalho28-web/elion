from elion.core.routing.task_profile import TaskProfile


class AdaptivePolicy:
    """Escolhe uma estratégia de roteamento conforme o perfil da tarefa."""

    def select_strategy(self, profile: TaskProfile) -> str:
        if not isinstance(profile, TaskProfile):
            raise TypeError("profile precisa ser um TaskProfile.")

        if profile.urgency == "high":
            return "speed"

        if profile.complexity == "simple":
            return "economy"

        if profile.complexity in {"moderate", "complex"}:
            return "balanced"

        raise ValueError("Perfil de tarefa não reconhecido.")
