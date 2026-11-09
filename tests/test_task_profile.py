import pytest

from elion.core.routing.task_profile import TaskProfile
from elion.core.usage.models import TokenUsage


def test_cria_perfil_com_valores_padrao():
    profile = TaskProfile()

    assert profile.complexity == "moderate"
    assert profile.urgency == "normal"
    assert profile.budget_limit is None
    assert profile.required_capabilities == ()
    assert profile.estimated_usage == TokenUsage(0, 0)


def test_cria_perfil_personalizado():
    profile = TaskProfile(
        complexity="complex",
        urgency="high",
        budget_limit=0.50,
        required_capabilities=("tools", "vision"),
        estimated_usage=TokenUsage(1000, 2000),
    )

    assert profile.complexity == "complex"
    assert profile.urgency == "high"
    assert profile.budget_limit == 0.50
    assert profile.required_capabilities == ("tools", "vision")
    assert profile.estimated_usage == TokenUsage(1000, 2000)


@pytest.mark.parametrize("value", ["easy", "extreme", "", None])
def test_rejeita_complexidade_invalida(value):
    with pytest.raises(ValueError):
        TaskProfile(complexity=value)


@pytest.mark.parametrize("value", ["urgent", "slow", "", None])
def test_rejeita_urgencia_invalida(value):
    with pytest.raises(ValueError):
        TaskProfile(urgency=value)


@pytest.mark.parametrize("value", [-1, True, float("inf"), float("nan")])
def test_rejeita_orcamento_invalido(value):
    with pytest.raises((TypeError, ValueError)):
        TaskProfile(budget_limit=value)


@pytest.mark.parametrize(
    "capability",
    ["streaming", "tools", "vision", "audio_input", "audio_output", "structured_output"],
)
def test_aceita_capacidades_conhecidas(capability):
    profile = TaskProfile(required_capabilities=(capability,))
    assert profile.required_capabilities == (capability,)


def test_rejeita_capacidade_desconhecida():
    with pytest.raises(ValueError):
        TaskProfile(required_capabilities=("telepathy",))


def test_rejeita_capacidades_duplicadas():
    with pytest.raises(ValueError):
        TaskProfile(required_capabilities=("vision", "vision"))


def test_rejeita_consumo_que_nao_seja_token_usage():
    with pytest.raises(TypeError):
        TaskProfile(estimated_usage="1000 tokens")


@pytest.mark.parametrize(
    "usage",
    [TokenUsage(-1, 100), TokenUsage(100, -1)],
)
def test_rejeita_tokens_negativos(usage):
    with pytest.raises(ValueError):
        TaskProfile(estimated_usage=usage)


def test_perfil_e_imutavel():
    profile = TaskProfile()

    with pytest.raises(AttributeError):
        profile.complexity = "complex"


def test_categoria_padrao_e_general_qa():
    profile = TaskProfile()

    assert profile.category == "general_qa"


@pytest.mark.parametrize(
    "category",
    [
        "general_qa",
        "reasoning",
        "coding",
        "research",
        "instruction_following",
    ],
)
def test_aceita_categorias_conhecidas(category):
    profile = TaskProfile(category=category)

    assert profile.category == category


def test_rejeita_categoria_desconhecida():
    with pytest.raises(ValueError):
        TaskProfile(category="categoria_inexistente")


def test_rejeita_categoria_que_nao_seja_texto():
    with pytest.raises(TypeError):
        TaskProfile(category=None)
