from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from elion.core.assistant import ElionAssistant
from elion.core.errors import ProviderAuthenticationError
from elion.core.providers.base import BaseAIProvider, ProviderResult
from elion.core.providers.mock import MockAIProvider
from elion.core.routing.task_profile import TaskProfile
from elion.core.usage.models import ProviderPricing, TokenUsage
from elion.core.usage.pricing_registry import PricingRegistry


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

    result = assistant.process_message_result("Olá, ELION!")

    assert result.response == "Resposta do provider selecionado: Olá, ELION!"
    assert result.execution_metadata.provider_id == provider.provider_id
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

    result = assistant.process_message_result("Teste de tokens")

    metadata = result.execution_metadata

    assert metadata.provider_id == provider.provider_id
    assert metadata.input_tokens == 12
    assert metadata.output_tokens == 8
    assert metadata.status == "success"


def test_assistant_trata_ausencia_de_provider():
    class EmptyRouter:
        def select_candidates_for_task_adaptive(self, profile):
            raise LookupError("Nenhum provider disponível.")

    assistant = ElionAssistant(model_router=EmptyRouter())

    result = assistant.process_message_result("Olá, ELION!")

    assert "Não foi possível encontrar um modelo" in result.response
    assert result.execution_metadata.provider_id is None
    assert result.execution_metadata.status == "error"


def test_assistant_classifica_mensagem_simples_localmente():
    provider = TrackingMockProvider()
    router = RecordingRouter(provider)
    assistant = ElionAssistant(model_router=router)

    result = assistant.process_message_result("Olá, ELION!")

    assert result.task_interpretation is not None
    assert result.task_interpretation.profile.complexity == "simple"
    assert result.task_interpretation.needs_ai is False
    assert router.received_profile.complexity == "simple"


def test_assistant_classifica_comparacao_localmente():
    provider = TrackingMockProvider()
    router = RecordingRouter(provider)
    assistant = ElionAssistant(model_router=router)

    result = assistant.process_message_result("Compare Gemini e DeepSeek.")

    assert router.received_profile.complexity == "moderate"
    assert result.task_interpretation.needs_ai is False


def test_assistant_usa_perfil_neutro_quando_classificacao_e_incerta():
    provider = TrackingMockProvider()
    router = RecordingRouter(provider)
    assistant = ElionAssistant(model_router=router)

    result = assistant.process_message_result("Faça isso para mim.")

    assert result.task_interpretation.needs_ai is True
    assert router.received_profile == TaskProfile()


def test_assistant_prioriza_perfil_fornecido_manualmente():
    provider = TrackingMockProvider()
    router = RecordingRouter(provider)
    assistant = ElionAssistant(model_router=router)

    profile = TaskProfile(
        complexity="complex",
        urgency="high",
    )

    result = assistant.process_message_result("Olá!", task_profile=profile)

    assert router.received_profile is profile
    assert result.task_interpretation is None


def test_assistant_sem_roteador_nao_interpreta_tarefa():
    provider = TrackingMockProvider()
    assistant = ElionAssistant(provider=provider)

    result = assistant.process_message_result("Olá!")

    assert result.task_interpretation is None


def test_assistant_nao_armazena_campos_last_na_instancia():
    assistant = ElionAssistant(model_router=RecordingRouter(TrackingMockProvider()))

    assistant.process_message_result("Olá, ELION!")

    assert not hasattr(assistant, "last_provider_id")
    assert not hasattr(assistant, "last_execution_metadata")
    assert not hasattr(assistant, "last_task_interpretation")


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
def test_mensagem_invalida_apos_valida_tem_resultado_proprio(
    message,
    user_id,
    expected,
):
    provider = TrackingMockProvider()
    assistant = ElionAssistant(model_router=RecordingRouter(provider))
    valid = assistant.process_message_result("Olá, ELION!")

    invalid = assistant.process_message_result(message, user_id=user_id)

    assert invalid.response == expected
    assert invalid.execution_metadata is None
    assert invalid.task_interpretation is None
    assert valid.execution_metadata.provider_id == provider.provider_id
    assert valid.execution_metadata.status == "success"
    assert valid.task_interpretation is not None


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

    result = assistant.process_message_result("Teste de fallback")

    assert result.response == "Resposta do fallback: Teste de fallback"
    assert primary.generate_conversation_result.call_count == 1

    metadata = result.execution_metadata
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

    result = assistant.process_message_result("Teste de falha total")

    assert result.response == "Não foi possível conectar ao provedor de IA."
    assert primary.generate_conversation_result.call_count == 1
    assert fallback.generate_conversation_result.call_count == 1


    metadata = result.execution_metadata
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

    result = assistant.process_message_result("Teste de circuitos abertos")

    assert "Não foi possível encontrar um modelo" in result.response
    primary.generate_conversation_result.assert_not_called()
    fallback.generate_conversation_result.assert_not_called()

    assert result.execution_metadata.provider_id is None
    assert result.execution_metadata.input_tokens is None
    assert result.execution_metadata.output_tokens is None
    assert result.execution_metadata.status == "error"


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

    result = assistant.process_message_result("Teste de autenticação")

    assert result.response == "Não foi possível autenticar com o provedor de IA."
    assert primary.generate_conversation_result.call_count == 1
    fallback.generate_conversation_result.assert_not_called()


    metadata = result.execution_metadata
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

    result = assistant.process_message_result("Teste de resposta inválida")

    assert result.response == "O provedor de IA retornou uma resposta inválida."
    assert primary.generate_conversation_result.call_count == 1
    fallback.generate_conversation_result.assert_not_called()


    metadata = result.execution_metadata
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

    with pytest.raises(ValueError, match="Erro inesperado") as caught:
        assistant.process_message("Teste de erro inesperado")

    metadata = caught.value.elion_execution_metadata
    assert caught.value.elion_task_interpretation is not None

    assert metadata.provider_id == fallback.provider_id
    assert metadata.input_tokens == 200
    assert metadata.output_tokens == 100
    assert metadata.status == "error"


@pytest.mark.parametrize("other_message", ["   ", "Compare Gemini e DeepSeek."])
def test_chamadas_sobrepostas_mantem_metadados_proprios(other_message):
    provider = TrackingMockProvider()
    reached_provider = Event()
    release_provider = Event()

    def generate(messages):
        if messages[-1]["content"] == "Olá, ELION!":
            reached_provider.set()
            assert release_provider.wait(timeout=5)
            return ProviderResult(
                "Resposta da primeira chamada", TokenUsage(1_000_000, 500_000)
            )
        raise ProviderAuthenticationError("Falha simulada")

    provider.generate_conversation_result = generate
    registry = PricingRegistry()
    registry.register(provider.provider_id, ProviderPricing(1.32, 3.96))
    assistant = ElionAssistant(
        model_router=RecordingRouter(provider),
        pricing_registry=registry,
    )

    with ThreadPoolExecutor(max_workers=2) as executor:
        future = executor.submit(
            assistant.process_message_result, "Olá, ELION!", user_id="primeiro"
        )
        try:
            assert reached_provider.wait(timeout=5)
            other = executor.submit(
                assistant.process_message_result, other_message, user_id="segundo"
            ).result(timeout=5)
            assert not future.done()
        finally:
            release_provider.set()
        first = future.result(timeout=5)

    assert first.response == "Resposta da primeira chamada"
    assert first.execution_metadata.provider_id == provider.provider_id
    assert first.execution_metadata.status == "success"
    assert first.execution_metadata.input_tokens == 1_000_000
    assert first.execution_metadata.output_tokens == 500_000
    assert first.execution_metadata.estimated_cost == pytest.approx(3.30)
    assert first.task_interpretation.profile.complexity == "simple"

    if not other_message.strip():
        assert other.response == "Por favor, envie uma mensagem."
        assert other.execution_metadata is None
        assert other.task_interpretation is None
    else:
        assert other.response == "Não foi possível autenticar com o provedor de IA."
        assert other.execution_metadata.provider_id == provider.provider_id
        assert other.execution_metadata.status == "error"
        assert other.execution_metadata.input_tokens is None
        assert other.execution_metadata.output_tokens is None
        assert other.execution_metadata.estimated_cost is None
        assert other.task_interpretation.profile.complexity == "moderate"


def test_assistant_prazo_total_cobre_retry_e_fallback():
    from time import monotonic

    entered = Event()
    release = Event()

    class BlockingProvider(BaseAIProvider):
        provider_name = "blocking"
        model_name = "modelo"

        def __init__(self, label):
            self.label = label
            self.calls = 0

        def generate_response(self, message):
            return "não usado"

        def generate_conversation_result(self, messages):
            self.calls += 1
            entered.set()
            assert release.wait(timeout=5)
            return ProviderResult("Resposta atrasada")

    primary = BlockingProvider("primary")
    fallback = BlockingProvider("fallback")

    class MultiProviderRouter:
        def select_candidates_for_task_adaptive(self, profile):
            return (primary, fallback)

    assistant = ElionAssistant(
        model_router=MultiProviderRouter(),
        provider_timeout_seconds=0.01,
    )
    try:
        started = monotonic()
        result = assistant.process_message_result("Teste de prazo total")
        elapsed = monotonic() - started

        assert entered.is_set()
        assert result.response == "O provedor de IA demorou demais para responder."
        assert result.execution_metadata.status == "error"
        assert primary.calls == 1
        assert fallback.calls == 0
        assert elapsed < 1
    finally:
        release.set()


def test_timeout_bloqueia_retry_e_fallback_e_ignora_falha_tardia_no_breaker():
    import threading
    from elion.core.errors import ProviderConnectionError
    from elion.core.recovery.circuit_breaker import CircuitBreaker, CircuitState
    from elion.core.recovery.executor import RecoveryExecutor
    from elion.core.recovery.policy import RecoveryPolicy

    entered = Event()
    release = Event()
    finished = Event()

    class LateFailingProvider(BaseAIProvider):
        provider_name = "primary-late-fail"
        model_name = "modelo"

        def __init__(self):
            self.calls = 0

        def generate_response(self, message):
            return "não usado"

        def generate_conversation_result(self, messages):
            self.calls += 1
            entered.set()
            assert release.wait(timeout=5)
            finished.set()
            raise ProviderConnectionError("Falha atrasada")

    class FallbackProvider(BaseAIProvider):
        provider_name = "fallback-timeout"
        model_name = "modelo"

        def __init__(self):
            self.calls = 0

        def generate_response(self, message):
            return "não usado"

        def generate_conversation_result(self, messages):
            self.calls += 1
            return ProviderResult("Não deveria executar")

    primary = LateFailingProvider()
    fallback = FallbackProvider()
    breaker = CircuitBreaker(failure_threshold=1)

    class MultiProviderRouter:
        def select_candidates_for_task_adaptive(self, profile):
            return (primary, fallback)

    executor = RecoveryExecutor(
        policy=RecoveryPolicy(max_retries=1),
        circuit_breakers={primary.provider_id: breaker},
    )
    assistant = ElionAssistant(
        model_router=MultiProviderRouter(),
        recovery_executor=executor,
        provider_timeout_seconds=0.01,
    )

    def join_provider_workers():
        for worker in list(threading.enumerate()):
            if worker.name == "elion-provider-call":
                worker.join(timeout=5)
                assert not worker.is_alive()

    try:
        result = assistant.process_message_result("Teste de falha atrasada")

        assert entered.is_set()
        assert result.response == "O provedor de IA demorou demais para responder."
        assert result.execution_metadata.status == "error"
        assert primary.calls == 1
        assert fallback.calls == 0
        assert breaker.state is CircuitState.CLOSED
        assert breaker.failure_count == 0

        release.set()
        assert finished.wait(timeout=5)
        join_provider_workers()

        assert primary.calls == 1
        assert fallback.calls == 0
        assert breaker.state is CircuitState.CLOSED
        assert breaker.failure_count == 0
    finally:
        release.set()
        join_provider_workers()


def test_timeout_ignora_sucesso_tardio_no_circuit_breaker():
    import threading
    from elion.core.recovery.circuit_breaker import CircuitBreaker, CircuitState
    from elion.core.recovery.executor import RecoveryExecutor
    from elion.core.recovery.policy import RecoveryPolicy

    entered = Event()
    release = Event()
    finished = Event()

    class LateSuccessProvider(BaseAIProvider):
        provider_name = "late-success"
        model_name = "modelo"

        def __init__(self):
            self.calls = 0

        def generate_response(self, message):
            return "não usado"

        def generate_conversation_result(self, messages):
            self.calls += 1
            entered.set()
            assert release.wait(timeout=5)
            finished.set()
            return ProviderResult("Resposta atrasada")

    provider = LateSuccessProvider()
    breaker = CircuitBreaker(failure_threshold=3)
    breaker.record_failure()
    breaker.record_failure()

    class SingleProviderRouter:
        def select_candidates_for_task_adaptive(self, profile):
            return (provider,)

    executor = RecoveryExecutor(
        policy=RecoveryPolicy(max_retries=1),
        circuit_breakers={provider.provider_id: breaker},
    )
    assistant = ElionAssistant(
        model_router=SingleProviderRouter(),
        recovery_executor=executor,
        provider_timeout_seconds=0.01,
    )

    def join_provider_workers():
        for worker in list(threading.enumerate()):
            if worker.name == "elion-provider-call":
                worker.join(timeout=5)
                assert not worker.is_alive()

    try:
        result = assistant.process_message_result("Teste de sucesso atrasado")

        assert entered.is_set()
        assert result.execution_metadata.status == "error"
        assert provider.calls == 1
        assert breaker.state is CircuitState.CLOSED
        assert breaker.failure_count == 2

        release.set()
        assert finished.wait(timeout=5)
        join_provider_workers()

        assert provider.calls == 1
        assert breaker.state is CircuitState.CLOSED
        assert breaker.failure_count == 2
    finally:
        release.set()
        join_provider_workers()


def test_timeout_em_half_open_libera_sondagem_e_ignora_resultado_tardio(monkeypatch):
    import threading
    from elion.core.errors import ProviderConnectionError
    from elion.core.recovery.circuit_breaker import CircuitBreaker, CircuitState
    from elion.core.recovery.executor import RecoveryExecutor
    from elion.core.recovery.policy import RecoveryPolicy

    clock = [100.0]
    monkeypatch.setattr(
        "elion.core.recovery.circuit_breaker.monotonic",
        lambda: clock[0],
    )
    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=30)
    breaker.record_failure()
    clock[0] += 30

    entered = Event()
    release = Event()
    finished = Event()

    class LateFailingProvider(BaseAIProvider):
        provider_name = "shared-half-open"
        model_name = "modelo"

        def __init__(self):
            self.calls = 0

        def generate_response(self, message):
            return "não usado"

        def generate_conversation_result(self, messages):
            self.calls += 1
            entered.set()
            assert release.wait(timeout=5)
            finished.set()
            raise ProviderConnectionError("Falha atrasada")

    class RecoveryProvider(BaseAIProvider):
        provider_name = "shared-half-open"
        model_name = "modelo"

        def __init__(self):
            self.calls = 0

        def generate_response(self, message):
            return "não usado"

        def generate_conversation_result(self, messages):
            self.calls += 1
            return ProviderResult("Resposta recuperada")

    late_provider = LateFailingProvider()
    recovery_provider = RecoveryProvider()
    candidates = [(late_provider,)]

    class DynamicRouter:
        def select_candidates_for_task_adaptive(self, profile):
            return candidates[0]

    executor = RecoveryExecutor(
        policy=RecoveryPolicy(max_retries=1),
        circuit_breakers={late_provider.provider_id: breaker},
    )
    assistant = ElionAssistant(
        model_router=DynamicRouter(),
        recovery_executor=executor,
        provider_timeout_seconds=0.01,
    )

    def join_provider_workers():
        for worker in list(threading.enumerate()):
            if worker.name == "elion-provider-call":
                worker.join(timeout=5)
                assert not worker.is_alive()

    try:
        timed_out = assistant.process_message_result("Sondagem que expira")

        assert entered.is_set()
        assert timed_out.response == "O provedor de IA demorou demais para responder."
        assert late_provider.calls == 1
        assert breaker.state is CircuitState.OPEN
        assert breaker.failure_count == 1
        assert breaker.acquire_request() is None

        clock[0] += 30
        candidates[0] = (recovery_provider,)
        recovered = assistant.process_message_result("Nova recuperação")

        assert recovered.response == "Resposta recuperada"
        assert recovered.execution_metadata.status == "success"
        assert recovery_provider.calls == 1
        assert breaker.state is CircuitState.CLOSED
        assert breaker.failure_count == 0

        release.set()
        assert finished.wait(timeout=5)
        join_provider_workers()

        assert late_provider.calls == 1
        assert recovery_provider.calls == 1
        assert breaker.state is CircuitState.CLOSED
        assert breaker.failure_count == 0
    finally:
        release.set()
        join_provider_workers()
