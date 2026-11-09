import pytest

from elion.core.task_interpreter import TaskInterpreter


def test_classifica_solicitacao_simples_sem_chamar_ia():
    result = TaskInterpreter().interpret("Olá, tudo bem?")

    assert result.profile.complexity == "simple"
    assert result.profile.urgency == "normal"
    assert result.needs_ai is False


def test_classifica_solicitacao_moderada():
    result = TaskInterpreter().interpret("Compare Gemini e DeepSeek.")

    assert result.profile.complexity == "moderate"
    assert result.needs_ai is False


def test_classifica_solicitacao_complexa():
    result = TaskInterpreter().interpret(
        "Faça uma auditoria da arquitetura e identifique os riscos."
    )

    assert result.profile.complexity == "complex"
    assert result.needs_ai is False


def test_identifica_urgencia_explicita():
    result = TaskInterpreter().interpret(
        "Explique isso imediatamente."
    )

    assert result.profile.urgency == "high"


def test_nao_confunde_complexidade_com_urgencia():
    result = TaskInterpreter().interpret(
        "Faça uma auditoria completa da arquitetura."
    )

    assert result.profile.complexity == "complex"
    assert result.profile.urgency == "normal"


def test_identifica_necessidade_de_ferramenta():
    result = TaskInterpreter().interpret(
        "Pesquise informações sobre Python."
    )

    assert "tools" in result.profile.required_capabilities


def test_identifica_saida_estruturada():
    result = TaskInterpreter().interpret(
        "Organize os dados em formato JSON."
    )

    assert "structured_output" in result.profile.required_capabilities


def test_aceita_capacidades_informadas_pela_interface():
    result = TaskInterpreter().interpret(
        "Resuma este conteúdo.",
        required_capabilities=("vision",),
    )

    assert "vision" in result.profile.required_capabilities


def test_rejeita_mensagem_vazia():
    with pytest.raises(ValueError):
        TaskInterpreter().interpret("   ")


def test_rejeita_mensagem_que_nao_seja_string():
    with pytest.raises(TypeError):
        TaskInterpreter().interpret(123)


def test_rejeita_limite_de_confianca_invalido():
    with pytest.raises(ValueError):
        TaskInterpreter(confidence_threshold=1.5)


def test_estima_tokens_de_entrada():
    result = TaskInterpreter().interpret("12345678")

    assert result.profile.estimated_usage.input_tokens == 2
    assert result.profile.estimated_usage.output_tokens == 0


def test_mensagem_simples_nao_exige_ia_por_padrao():
    result = TaskInterpreter().interpret("Olá, tudo bem?")

    assert result.profile.complexity == "simple"
    assert result.needs_ai is False


def test_mensagem_ambigua_solicita_interpretacao_por_ia():
    result = TaskInterpreter().interpret("Faça isso para mim.")

    assert result.needs_ai is True
    assert result.confidence < 0.75


def test_negacao_de_pesquisa_nao_solicita_ferramenta():
    result = TaskInterpreter().interpret("Não pesquise sobre isso.")

    assert "tools" not in result.profile.required_capabilities


def test_explicacao_sobre_pesquisa_nao_ativa_ferramenta_por_substring():
    result = TaskInterpreter().interpret(
        "Explique o significado da palavra pesquisar."
    )

    assert "tools" not in result.profile.required_capabilities


def test_capacidades_duplicadas_sao_rejeitadas():
    with pytest.raises(ValueError):
        TaskInterpreter().interpret(
            "Resuma este texto.",
            required_capabilities=("vision", "vision"),
        )


def test_capacidade_desconhecida_e_rejeitada():
    with pytest.raises(ValueError):
        TaskInterpreter().interpret(
            "Resuma este texto.",
            required_capabilities=("capacidade_inexistente",),
        )


def test_capacidades_precisam_ser_tupla_ou_lista():
    with pytest.raises(TypeError):
        TaskInterpreter().interpret(
            "Resuma este texto.",
            required_capabilities="vision",
        )


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Depure este código Python.", "coding"),
        ("Investigue fontes confiáveis sobre o assunto.", "research"),
        ("Calcule 18 vezes 7.", "reasoning"),
        ("Siga exatamente estas instruções.", "instruction_following"),
        ("Olá, tudo bem?", "general_qa"),
    ],
)
def test_classifica_categoria_da_tarefa(message, expected):
    result = TaskInterpreter().interpret(message)

    assert result.profile.category == expected


def test_categoria_estruturada_nao_substitui_capacidade():
    result = TaskInterpreter().interpret(
        "Organize os dados em formato JSON."
    )

    assert result.profile.category == "general_qa"
    assert "structured_output" in result.profile.required_capabilities


def test_mensagem_ambigua_mantem_categoria_generica():
    result = TaskInterpreter().interpret("Faça isso para mim.")

    assert result.profile.category == "general_qa"
    assert result.needs_ai is True
