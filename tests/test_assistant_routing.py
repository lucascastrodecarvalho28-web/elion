import pytest
from elion.core.assistant import ElionAssistant
from elion.core.providers.base import ProviderResult
from elion.core.providers.mock import MockAIProvider
from elion.core.routing.task_profile import TaskProfile
from elion.core.usage.models import TokenUsage


class RecordingRouter:
    def __init__(self, provider):
        self.provider = provider
        self.received_profile = None

    def select_candidates_for_task_adaptive(self, profile):
        self.received_profile = profile
        return (self.provider,)


class TrackingMockProvider(MockAIProvider):
    def generate_conversation_result(self, messages):
        return ProviderResult(
            f"Resposta do provider selecionado: {messages[-1]['content']}",
            TokenUsage(input_tokens=12, output_tokens=8),
        )


def test_assistant_seleciona_provider_pelo_router():
    provider = TrackingMockProvider()
    router = RecordingRouter(provider)
    assistant = ElionAssistant(model_router=router)

    response = assistant.process_message("Olá, ELION!")

    assert response == "Resposta do provider selecionado: Olá, ELION!"
    assert assistant.last_provider_id == provider.provider_id
    assert router.received_profile is not None


def test_assistant_encaminha_task_profile_personalizado():
    provider = TrackingMockProvider()
    router = RecordingRouter(provider)
    assistant = ElionAssistant(model_router=router)

    profile = TaskProfile(
        complexity="simple",
        urgency="high",
        required_capabilities=(),
    )

    assistant.process_message("Teste de perfil", task_profile=profile)

    assert router.received_profile is profile


def test_assistant_registra_tokens_do_provider_selecionado():
    provider = TrackingMockProvider()
    router = RecordingRouter(provider)
    assistant = ElionAssistant(model_router=router)

    assistant.process_message("Teste de tokens")

    metadata = assistant.last_execution_metadata

    assert metadata.provider_id == provider.provider_id
    assert metadata.input_tokens == 12
    assert metadata.output_tokens == 8
    assert metadata.status == "success"


def test_assistant_trata_ausencia_de_provider():
    class EmptyRouter:
        def select_candidates_for_task_adaptive(self, profile):
            raise LookupError("Nenhum provider disponível.")

    assistant = ElionAssistant(model_router=EmptyRouter())

    response = assistant.process_message("Olá, ELION!")

    assert "Não foi possível encontrar um modelo" in response
    assert assistant.last_provider_id is None
    assert assistant.last_execution_metadata.provider_id is None
    assert assistant.last_execution_metadata.status == "error"


def test_assistant_classifica_mensagem_simples_localmente():
    provider = TrackingMockProvider()
    router = RecordingRouter(provider)
    assistant = ElionAssistant(model_router=router)

    assistant.process_message("Olá, ELION!")

    assert assistant.last_task_interpretation is not None
    assert assistant.last_task_interpretation.profile.complexity == "simple"
    assert assistant.last_task_interpretation.needs_ai is False
    assert router.received_profile.complexity == "simple"


def test_assistant_classifica_comparacao_localmente():
    provider = TrackingMockProvider()
    router = RecordingRouter(provider)
    assistant = ElionAssistant(model_router=router)

    assistant.process_message("Compare Gemini e DeepSeek.")

    assert router.received_profile.complexity == "moderate"
    assert assistant.last_task_interpretation.needs_ai is False


def test_assistant_usa_perfil_neutro_quando_classificacao_e_incerta():
    provider = TrackingMockProvider()
    router = RecordingRouter(provider)
    assistant = ElionAssistant(model_router=router)

    assistant.process_message("Faça isso para mim.")

    assert assistant.last_task_interpretation.needs_ai is True
    assert router.received_profile == TaskProfile()


def test_assistant_prioriza_perfil_fornecido_manualmente():
    provider = TrackingMockProvider()
    router = RecordingRouter(provider)
    assistant = ElionAssistant(model_router=router)

    profile = TaskProfile(
        complexity="complex",
        urgency="high",
    )

    assistant.process_message("Olá!", task_profile=profile)

    assert router.received_profile is profile
    assert assistant.last_task_interpretation is None


def test_assistant_limpa_interpretacao_anterior_sem_roteador():
    from elion.core.task_interpreter import TaskInterpreter

    provider = TrackingMockProvider()
    assistant = ElionAssistant(provider=provider)

    assistant.last_task_interpretation = TaskInterpreter().interpret(
        "Explique detalhadamente a arquitetura de um sistema."
    )

    assistant.process_message("Olá!")

    assert assistant.last_task_interpretation is None


def make_assistant_com_campos_last_preenchidos():
    provider = TrackingMockProvider()
    assistant = ElionAssistant(model_router=RecordingRouter(provider))

    assistant.process_message("Olá, ELION!")

    return assistant, provider


def test_assistant_recem_criado_tem_campos_last_none():
    assistant = ElionAssistant()

    assert assistant.last_provider_id is None
    assert assistant.last_execution_metadata is None
    assert assistant.last_task_interpretation is None


def test_mensagem_valida_preenche_todos_os_campos_last():
    assistant, provider = make_assistant_com_campos_last_preenchidos()

    assert assistant.last_provider_id == provider.provider_id
    assert assistant.last_execution_metadata is not None
    assert assistant.last_execution_metadata.provider_id == provider.provider_id
    assert assistant.last_execution_metadata.status == "success"
    assert assistant.last_task_interpretation is not None


@pytest.mark.parametrize(
    "message,user_id,expected",
    [
        (123, "local-user", "Erro: a mensagem precisa ser um texto."),
        ("   ", "local-user", "Por favor, envie uma mensagem."),
        (
            "A" * 4001,
            "local-user",
            "Sua mensagem ultrapassou o limite de 4.000 caracteres.",
        ),
        ("Olá", "", "Erro: identificador do usuário inválido."),
        ("Olá", "   ", "Erro: identificador do usuário inválido."),
    ],
)
def test_mensagem_invalida_apos_valida_limpa_campos_last(
    message,
    user_id,
    expected,
):
    assistant, provider = make_assistant_com_campos_last_preenchidos()

    assert assistant.last_provider_id == provider.provider_id
    assert assistant.last_execution_metadata is not None
    assert assistant.last_task_interpretation is not None

    resposta = assistant.process_message(message, user_id=user_id)

    assert resposta == expected
    assert assistant.last_provider_id is None
    assert assistant.last_execution_metadata is None
    assert assistant.last_task_interpretation is None


def test_assistant_registra_provider_que_responde_apos_fallback():
    from unittest.mock import MagicMock

    from elion.core.errors import ProviderConnectionError
    from elion.core.recovery.executor import RecoveryExecutor
    from elion.core.recovery.policy import RecoveryPolicy

    primary = TrackingMockProvider()
    primary.provider_name = "primary"
    primary.model_name = "model"

    fallback = TrackingMockProvider()
    fallback.provider_name = "fallback"
    fallback.model_name = "model"

    primary.generate_conversation_result = MagicMock(
        side_effect=ProviderConnectionError("Falha simulada")
    )

    def responder(messages):
        return ProviderResult(
            f"Resposta do fallback: {messages[-1]['content']}",
            TokenUsage(input_tokens=20, output_tokens=10),
        )

    fallback.generate_conversation_result = responder

    class MultiProviderRouter:
        def select_candidates_for_task_adaptive(self, profile):
            return (primary, fallback)

    executor = RecoveryExecutor(
        policy=RecoveryPolicy(max_retries=0)
    )

    assistant = ElionAssistant(
        model_router=MultiProviderRouter(),
        recovery_executor=executor,
    )

    response = assistant.process_message("Teste de fallback")

    assert response == "Resposta do fallback: Teste de fallback"
    assert primary.generate_conversation_result.call_count == 1
    assert assistant.last_provider_id == fallback.provider_id

    metadata = assistant.last_execution_metadata
    assert metadata.provider_id == fallback.provider_id
    assert metadata.input_tokens == 20
    assert metadata.output_tokens == 10
    assert metadata.status == "success"


def test_assistant_identifica_ultimo_provider_quando_todos_falham():
    from unittest.mock import MagicMock

    from elion.core.errors import ProviderConnectionError
    from elion.core.recovery.executor import RecoveryExecutor
    from elion.core.recovery.policy import RecoveryPolicy

    primary = TrackingMockProvider()
    primary.provider_name = "primary"
    primary.model_name = "model"
    primary.generate_conversation_result = MagicMock(
        side_effect=ProviderConnectionError("Falha primária")
    )

    fallback = TrackingMockProvider()
    fallback.provider_name = "fallback"
    fallback.model_name = "model"
    fallback.generate_conversation_result = MagicMock(
        side_effect=ProviderConnectionError("Falha no fallback")
    )

    class MultiProviderRouter:
        def select_candidates_for_task_adaptive(self, profile):
            return (primary, fallback)

    executor = RecoveryExecutor(
        policy=RecoveryPolicy(max_retries=0)
    )

    assistant = ElionAssistant(
        model_router=MultiProviderRouter(),
        recovery_executor=executor,
    )

    response = assistant.process_message("Teste de falha total")

    assert response == "Não foi possível conectar ao provedor de IA."
    assert primary.generate_conversation_result.call_count == 1
    assert fallback.generate_conversation_result.call_count == 1

    assert assistant.last_provider_id == fallback.provider_id

    metadata = assistant.last_execution_metadata
    assert metadata.provider_id == fallback.provider_id
    assert metadata.input_tokens is None
    assert metadata.output_tokens is None
    assert metadata.estimated_cost is None
    assert metadata.status == "error"


def test_assistant_nao_registra_provider_quando_todos_circuitos_estao_abertos():
    from unittest.mock import MagicMock

    from elion.core.recovery.circuit_breaker import CircuitBreaker
    from elion.core.recovery.executor import RecoveryExecutor

    primary = TrackingMockProvider()
    primary.provider_name = "primary"
    primary.model_name = "model"
    primary.generate_conversation_result = MagicMock(return_value=ProviderResult("Não deveria executar"))

    fallback = TrackingMockProvider()
    fallback.provider_name = "fallback"
    fallback.model_name = "model"
    fallback.generate_conversation_result = MagicMock(return_value=ProviderResult("Não deveria executar"))

    primary_breaker = CircuitBreaker(failure_threshold=1)
    fallback_breaker = CircuitBreaker(failure_threshold=1)

    primary_breaker.record_failure()
    fallback_breaker.record_failure()

    class MultiProviderRouter:
        def select_candidates_for_task_adaptive(self, profile):
            return (primary, fallback)

    executor = RecoveryExecutor(
        circuit_breakers={
            primary.provider_id: primary_breaker,
            fallback.provider_id: fallback_breaker,
        }
    )

    assistant = ElionAssistant(
        model_router=MultiProviderRouter(),
        recovery_executor=executor,
    )

    response = assistant.process_message("Teste de circuitos abertos")

    assert "Não foi possível encontrar um modelo" in response
    primary.generate_conversation_result.assert_not_called()
    fallback.generate_conversation_result.assert_not_called()

    assert assistant.last_provider_id is None
    assert assistant.last_execution_metadata.provider_id is None
    assert assistant.last_execution_metadata.input_tokens is None
    assert assistant.last_execution_metadata.output_tokens is None
    assert assistant.last_execution_metadata.status == "error"


def test_assistant_nao_faz_fallback_em_erro_de_autenticacao():
    from unittest.mock import MagicMock

    from elion.core.errors import ProviderAuthenticationError
    from elion.core.recovery.circuit_breaker import (
        CircuitBreaker,
        CircuitState,
    )
    from elion.core.recovery.executor import RecoveryExecutor
    from elion.core.recovery.policy import RecoveryPolicy

    primary = TrackingMockProvider()
    primary.provider_name = "primary"
    primary.model_name = "model"
    primary.generate_conversation_result = MagicMock(
        side_effect=ProviderAuthenticationError("Autenticação recusada")
    )

    fallback = TrackingMockProvider()
    fallback.provider_name = "fallback"
    fallback.model_name = "model"
    fallback.generate_conversation_result = MagicMock(return_value=ProviderResult("Não deveria executar"))

    primary_breaker = CircuitBreaker(failure_threshold=3)

    class MultiProviderRouter:
        def select_candidates_for_task_adaptive(self, profile):
            return (primary, fallback)

    executor = RecoveryExecutor(
        policy=RecoveryPolicy(max_retries=0),
        circuit_breakers={primary.provider_id: primary_breaker},
    )

    assistant = ElionAssistant(
        model_router=MultiProviderRouter(),
        recovery_executor=executor,
    )

    response = assistant.process_message("Teste de autenticação")

    assert response == "Não foi possível autenticar com o provedor de IA."
    assert primary.generate_conversation_result.call_count == 1
    fallback.generate_conversation_result.assert_not_called()

    assert assistant.last_provider_id == primary.provider_id

    metadata = assistant.last_execution_metadata
    assert metadata.provider_id == primary.provider_id
    assert metadata.input_tokens is None
    assert metadata.output_tokens is None
    assert metadata.status == "error"

    assert primary_breaker.state is CircuitState.CLOSED
    assert primary_breaker.failure_count == 0


def test_assistant_nao_faz_fallback_em_resposta_invalida():
    from unittest.mock import MagicMock

    from elion.core.recovery.circuit_breaker import (
        CircuitBreaker,
        CircuitState,
    )
    from elion.core.recovery.executor import RecoveryExecutor
    from elion.core.recovery.policy import RecoveryPolicy

    primary = TrackingMockProvider()
    primary.provider_name = "primary"
    primary.model_name = "model"
    primary.generate_conversation_result = MagicMock(return_value=ProviderResult(""))

    fallback = TrackingMockProvider()
    fallback.provider_name = "fallback"
    fallback.model_name = "model"
    fallback.generate_conversation_result = MagicMock(return_value=ProviderResult("Não deveria executar"))

    primary_breaker = CircuitBreaker(failure_threshold=3)

    class MultiProviderRouter:
        def select_candidates_for_task_adaptive(self, profile):
            return (primary, fallback)

    executor = RecoveryExecutor(
        policy=RecoveryPolicy(max_retries=0),
        circuit_breakers={primary.provider_id: primary_breaker},
    )

    assistant = ElionAssistant(
        model_router=MultiProviderRouter(),
        recovery_executor=executor,
    )

    response = assistant.process_message("Teste de resposta inválida")

    assert response == "O provedor de IA retornou uma resposta inválida."
    assert primary.generate_conversation_result.call_count == 1
    fallback.generate_conversation_result.assert_not_called()

    assert assistant.last_provider_id == primary.provider_id

    metadata = assistant.last_execution_metadata
    assert metadata.provider_id == primary.provider_id
    assert metadata.input_tokens is None
    assert metadata.output_tokens is None
    assert metadata.status == "error"

    assert primary_breaker.state is CircuitState.CLOSED
    assert primary_breaker.failure_count == 0


def test_assistant_nao_atribui_metricas_a_provider_errado_em_erro_generico():
    from unittest.mock import MagicMock

    from elion.core.recovery.circuit_breaker import CircuitBreaker
    from elion.core.recovery.executor import RecoveryExecutor

    primary = TrackingMockProvider()
    primary.provider_name = "primary"
    primary.model_name = "model"

    fallback = TrackingMockProvider()
    fallback.provider_name = "fallback"
    fallback.model_name = "model"

    def fail_after_usage(messages):
        error = ValueError("Erro inesperado")
        error.elion_usage = TokenUsage(200, 100)
        raise error

    fallback.generate_conversation_result = MagicMock(
        side_effect=fail_after_usage
    )

    primary_breaker = CircuitBreaker(failure_threshold=1)
    primary_breaker.record_failure()

    class MultiProviderRouter:
        def select_candidates_for_task_adaptive(self, profile):
            return (primary, fallback)

    executor = RecoveryExecutor(
        circuit_breakers={primary.provider_id: primary_breaker}
    )

    assistant = ElionAssistant(
        model_router=MultiProviderRouter(),
        recovery_executor=executor,
    )

    with pytest.raises(ValueError, match="Erro inesperado"):
        assistant.process_message("Teste de erro inesperado")

    metadata = assistant.last_execution_metadata

    assert assistant.last_provider_id == fallback.provider_id
    assert metadata.provider_id == fallback.provider_id
    assert metadata.input_tokens == 200
    assert metadata.output_tokens == 100
    assert metadata.status == "error"
