import pytest

from elion.core.routing.adaptive_policy import AdaptivePolicy
from elion.core.routing.task_profile import TaskProfile


@pytest.fixture
def policy():
    return AdaptivePolicy()


@pytest.mark.parametrize(
    "complexity, urgency, expected",
    [
        ("simple", "normal", "economy"),
        ("moderate", "normal", "balanced"),
        ("complex", "normal", "balanced"),
        ("simple", "high", "speed"),
        ("moderate", "high", "speed"),
        ("complex", "high", "speed"),
        ("simple", "low", "economy"),
    ],
)
def test_escolhe_estrategia_conforme_perfil(
    policy, complexity, urgency, expected
):
    profile = TaskProfile(
        complexity=complexity,
        urgency=urgency,
    )

    assert policy.select_strategy(profile) == expected


def test_rejeita_perfil_invalido(policy):
    with pytest.raises(TypeError):
        policy.select_strategy("perfil inválido")
