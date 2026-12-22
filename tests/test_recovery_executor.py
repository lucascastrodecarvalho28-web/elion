from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import MagicMock

import pytest

from elion.core.errors import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)
from elion.core.providers.base import ProviderResult
from elion.core.usage.models import TokenUsage
from elion.core.recovery.circuit_breaker import CircuitBreaker, CircuitState
from elion.core.recovery.executor import RecoveryExecutor
from elion.core.recovery.policy import RecoveryPolicy


class FakeProvider:
    def __init__(self, provider_id, responses):
        self.provider_id = provider_id
        self.responses = list(responses)
        self.calls = 0

    def generate_conversation_result(self, conversation):
        self.calls += 1
        result = self.responses.pop(0)

        if isinstance(result, Exception):
            raise result

        return result if isinstance(result, ProviderResult) else ProviderResult(result)


@pytest.fixture
def policy():
    return RecoveryPolicy(max_retries=1)


@pytest.fixture
def conversation():
    return [{"role": "user", "content": "Olá, ELION!"}]


@pytest.mark.parametrize(
    "provider_id",
    ["", "   ", "\t\n", None, 123],
)
def test_executor_rejeita_provider_id_invalido(
    policy,
    conversation,
    provider_id,
):
    provider = FakeProvider(provider_id, ["Resposta"])
    executor = RecoveryExecutor(policy=policy)

    with pytest.raises(ValueError, match="provider_id válido"):
        executor.execute(providers=[provider], conversation=conversation)

    assert provider.calls == 0


def test_executor_usa_provider_prioritario(policy, conversation):
    primary = FakeProvider("primary:model", ["Resposta principal"])
    fallback = FakeProvider("fallback:model", ["Resposta alternativa"])

    executor = RecoveryExecutor(policy=policy)

    result = executor.execute(
        providers=[primary, fallback],
        conversation=conversation,
    )

    assert result.response == "Resposta principal"
    assert result.provider_id == "primary:model"
    assert primary.calls == 1
    assert fallback.calls == 0


def test_executor_repete_apos_erro_de_conexao(policy, conversation):
    primary = FakeProvider(
        "primary:model",
        [
            ProviderConnectionError("Falha temporária"),
            "Resposta recuperada",
        ],
    )

    executor = RecoveryExecutor(policy=policy)

    result = executor.execute(
        providers=[primary],
        conversation=conversation,
    )

    assert result.response == "Resposta recuperada"
    assert result.provider_id == "primary:model"
    assert primary.calls == 2


def test_executor_repete_apos_timeout(policy, conversation):
    primary = FakeProvider(
        "primary:model",
        [
            ProviderTimeoutError("Tempo excedido"),
            "Resposta recuperada",
        ],
    )

    executor = RecoveryExecutor(policy=policy)

    result = executor.execute(
        providers=[primary],
        conversation=conversation,
    )

    assert result.response == "Resposta recuperada"
    assert primary.calls == 2


def test_executor_faz_fallback_apos_falhas_de_conexao(
    policy, conversation
):
    primary = FakeProvider(
        "primary:model",
        [
            ProviderConnectionError("Falha 1"),
            ProviderConnectionError("Falha 2"),
        ],
    )
    fallback = FakeProvider("fallback:model", ["Resposta alternativa"])

    executor = RecoveryExecutor(policy=policy)

    result = executor.execute(
        providers=[primary, fallback],
        conversation=conversation,
    )

    assert result.response == "Resposta alternativa"
    assert result.provider_id == "fallback:model"
    assert primary.calls == 2
    assert fallback.calls == 1


def test_executor_faz_fallback_imediato_em_rate_limit(
    policy, conversation
):
    primary = FakeProvider(
        "primary:model",
        [ProviderRateLimitError("Limite atingido")],
    )
    fallback = FakeProvider("fallback:model", ["Resposta alternativa"])

    executor = RecoveryExecutor(policy=policy)

    result = executor.execute(
        providers=[primary, fallback],
        conversation=conversation,
    )

    assert result.response == "Resposta alternativa"
    assert primary.calls == 1
    assert fallback.calls == 1


@pytest.mark.parametrize(
    "error",
    [
        ProviderAuthenticationError("Credencial inválida"),
    ],
)
def test_executor_nao_faz_fallback_em_erro_de_autenticacao(
    policy, conversation, error
):
    primary = FakeProvider("primary:model", [error])
    fallback = FakeProvider("fallback:model", ["Não deveria executar"])

    executor = RecoveryExecutor(policy=policy)

    with pytest.raises(ProviderAuthenticationError):
        executor.execute(
            providers=[primary, fallback],
            conversation=conversation,
        )

    assert primary.calls == 1
    assert fallback.calls == 0


def test_executor_pula_provider_com_circuito_aberto(
    policy, conversation
):
    primary = FakeProvider("primary:model", ["Não deveria executar"])
    fallback = FakeProvider("fallback:model", ["Resposta alternativa"])

    breaker = CircuitBreaker(failure_threshold=1)
    breaker.record_failure()

    executor = RecoveryExecutor(
        policy=policy,
        circuit_breakers={"primary:model": breaker},
    )

    result = executor.execute(
        providers=[primary, fallback],
        conversation=conversation,
    )

    assert result.response == "Resposta alternativa"
    assert primary.calls == 0
    assert fallback.calls == 1


def test_executor_fecha_circuito_apos_sucesso(
    policy, conversation
):
    provider = FakeProvider("primary:model", ["Resposta válida"])
    breaker = CircuitBreaker(failure_threshold=1)

    executor = RecoveryExecutor(
        policy=policy,
        circuit_breakers={"primary:model": breaker},
    )

    result = executor.execute(
        providers=[provider],
        conversation=conversation,
    )

    assert result.response == "Resposta válida"
    assert breaker.failure_count == 0


def test_executor_nao_tenta_provider_sem_candidatos(
    policy, conversation
):
    executor = RecoveryExecutor(policy=policy)

    with pytest.raises(LookupError):
        executor.execute(
            providers=[],
            conversation=conversation,
        )


def test_executor_nao_modifica_historico_recebido(
    policy, conversation
):
    original = [message.copy() for message in conversation]
    provider = FakeProvider("primary:model", ["Resposta válida"])

    executor = RecoveryExecutor(policy=policy)

    executor.execute(
        providers=[provider],
        conversation=conversation,
    )

    assert conversation == original


def test_circuito_abre_durante_retry_e_impede_nova_chamada(
    policy, conversation
):
    primary = FakeProvider(
        "primary:model",
        [
            ProviderConnectionError("Falha de conexão"),
            "Não deveria executar",
        ],
    )
    fallback = FakeProvider(
        "fallback:model",
        ["Resposta alternativa"],
    )
    breaker = CircuitBreaker(failure_threshold=1)

    executor = RecoveryExecutor(
        policy=policy,
        circuit_breakers={"primary:model": breaker},
    )

    result = executor.execute(
        providers=[primary, fallback],
        conversation=conversation,
    )

    assert result.provider_id == "fallback:model"
    assert primary.calls == 1
    assert fallback.calls == 1


def test_executor_recupera_provider_em_half_open(
    policy, conversation, monkeypatch
):
    current_time = [100.0]

    monkeypatch.setattr(
        "elion.core.recovery.circuit_breaker.monotonic",
        lambda: current_time[0],
    )

    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=30,
    )
    breaker.record_failure()

    current_time[0] += 30

    provider = FakeProvider(
        "primary:model",
        ["Resposta após recuperação"],
    )

    executor = RecoveryExecutor(
        policy=policy,
        circuit_breakers={"primary:model": breaker},
    )

    result = executor.execute(
        providers=[provider],
        conversation=conversation,
    )

    assert result.response == "Resposta após recuperação"
    assert breaker.state.value == "closed"
    assert provider.calls == 1


def test_falha_em_half_open_reabre_circuito_e_usa_fallback(
    policy, conversation, monkeypatch
):
    current_time = [100.0]

    monkeypatch.setattr(
        "elion.core.recovery.circuit_breaker.monotonic",
        lambda: current_time[0],
    )

    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=30,
    )
    breaker.record_failure()

    current_time[0] += 30

    primary = FakeProvider(
        "primary:model",
        [ProviderConnectionError("Falha durante recuperação")],
    )
    fallback = FakeProvider(
        "fallback:model",
        ["Resposta alternativa"],
    )

    executor = RecoveryExecutor(
        policy=policy,
        circuit_breakers={"primary:model": breaker},
    )

    result = executor.execute(
        providers=[primary, fallback],
        conversation=conversation,
    )

    assert result.provider_id == "fallback:model"
    assert breaker.state.value == "open"
    assert primary.calls == 1
    assert fallback.calls == 1


def test_circuit_breakers_sao_isolados_por_provider(
    policy, conversation
):
    primary = FakeProvider(
        "primary:model",
        ["Não deveria executar"],
    )
    secondary = FakeProvider(
        "secondary:model",
        ["Resposta do segundo provider"],
    )

    primary_breaker = CircuitBreaker(failure_threshold=1)
    secondary_breaker = CircuitBreaker(failure_threshold=1)

    primary_breaker.record_failure()

    executor = RecoveryExecutor(
        policy=policy,
        circuit_breakers={
            "primary:model": primary_breaker,
            "secondary:model": secondary_breaker,
        },
    )

    result = executor.execute(
        providers=[primary, secondary],
        conversation=conversation,
    )

    assert result.provider_id == "secondary:model"
    assert primary.calls == 0
    assert secondary.calls == 1
    assert primary_breaker.state.value == "open"
    assert secondary_breaker.state.value == "closed"


def test_erro_de_resposta_nao_permite_fallback(
    policy, conversation
):
    from elion.core.errors import ProviderResponseError

    primary = FakeProvider(
        "primary:model",
        [ProviderResponseError("Resposta inválida")],
    )
    fallback = FakeProvider(
        "fallback:model",
        ["Não deveria executar"],
    )

    executor = RecoveryExecutor(policy=policy)

    with pytest.raises(ProviderResponseError):
        executor.execute(
            providers=[primary, fallback],
            conversation=conversation,
        )

    assert primary.calls == 1
    assert fallback.calls == 0


@pytest.mark.parametrize(
    "error",
    [
        ProviderRateLimitError("Limite atingido"),
        ProviderAuthenticationError("Credencial inválida"),
    ],
)
def test_erro_neutro_libera_tentativa_half_open(
    policy, conversation, monkeypatch, error
):
    current_time = [100.0]

    monkeypatch.setattr(
        "elion.core.recovery.circuit_breaker.monotonic",
        lambda: current_time[0],
    )

    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=30,
    )
    breaker.record_failure()
    current_time[0] += 30

    provider = FakeProvider("primary:model", [error])

    executor = RecoveryExecutor(
        policy=policy,
        circuit_breakers={"primary:model": breaker},
    )

    if isinstance(error, ProviderRateLimitError):
        fallback = FakeProvider(
            "fallback:model",
            ["Resposta alternativa"],
        )

        result = executor.execute(
            providers=[provider, fallback],
            conversation=conversation,
        )

        assert result.provider_id == "fallback:model"
        assert fallback.calls == 1
    else:
        with pytest.raises(ProviderAuthenticationError):
            executor.execute(
                providers=[provider],
                conversation=conversation,
            )

    assert breaker.state.value == "open"
    assert breaker.failure_count == 1
    assert breaker.allow_request() is False


def test_erro_generico_libera_tentativa_half_open(
    policy, conversation, monkeypatch
):
    current_time = [100.0]

    monkeypatch.setattr(
        "elion.core.recovery.circuit_breaker.monotonic",
        lambda: current_time[0],
    )

    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=30,
    )
    breaker.record_failure()
    current_time[0] += 30

    provider = FakeProvider(
        "primary:model",
        [ValueError("Erro inesperado")],
    )

    executor = RecoveryExecutor(
        policy=policy,
        circuit_breakers={"primary:model": breaker},
    )

    with pytest.raises(ValueError):
        executor.execute(
            providers=[provider],
            conversation=conversation,
        )

    assert breaker.state.value == "open"
    assert breaker.failure_count == 1


@pytest.mark.parametrize("invalid_response", ["", "   ", None, 123])
def test_executor_rejeita_resposta_invalida(
    policy, conversation, invalid_response
):
    from elion.core.errors import ProviderResponseError

    primary = FakeProvider("primary:model", [invalid_response])
    fallback = FakeProvider("fallback:model", ["Não deveria executar"])

    executor = RecoveryExecutor(policy=policy)

    with pytest.raises(ProviderResponseError):
        executor.execute(
            providers=[primary, fallback],
            conversation=conversation,
        )

    assert primary.calls == 1
    assert fallback.calls == 0


def test_resposta_invalida_nao_abre_circuit_breaker(
    policy, conversation
):
    from elion.core.errors import ProviderResponseError

    provider = FakeProvider("primary:model", [""])
    breaker = CircuitBreaker(failure_threshold=1)

    executor = RecoveryExecutor(
        policy=policy,
        circuit_breakers={"primary:model": breaker},
    )

    with pytest.raises(ProviderResponseError):
        executor.execute(
            providers=[provider],
            conversation=conversation,
        )

    assert breaker.state.value == "closed"
    assert breaker.failure_count == 0


def test_retry_e_fallback_retornam_uso_da_tentativa_que_respondeu(conversation):
    primary = FakeProvider("primary:model", [
        ProviderConnectionError("Falha inicial"),
        ProviderTimeoutError("Falha no retry"),
    ])
    fallback = FakeProvider("fallback:model", [
        ProviderResult("Resposta do fallback", TokenUsage(12, 7)),
    ])

    result = RecoveryExecutor().execute([primary, fallback], conversation)

    assert primary.calls == 2
    assert fallback.calls == 1
    assert result.provider_id == fallback.provider_id
    assert result.response == "Resposta do fallback"
    assert result.usage == TokenUsage(12, 7)


def test_criacao_concorrente_reutiliza_breaker_do_provider(monkeypatch):
    executor = RecoveryExecutor()
    factory_entered = Event()
    release_factory = Event()
    waiting = Event()
    lock = executor._breakers_lock

    def acquire():
        if not lock.acquire(blocking=False):
            waiting.set()
            lock.acquire()

    observed_lock = MagicMock()
    observed_lock.__enter__.side_effect = acquire
    observed_lock.__exit__.side_effect = lambda *_: lock.release()
    executor._breakers_lock = observed_lock
    breaker = CircuitBreaker()

    def create_breaker():
        factory_entered.set()
        assert release_factory.wait(timeout=5)
        return breaker

    factory = MagicMock(side_effect=create_breaker)
    monkeypatch.setattr("elion.core.recovery.executor.CircuitBreaker", factory)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(executor._get_circuit_breaker, "shared:model")
        try:
            assert factory_entered.wait(timeout=5)
            second = pool.submit(executor._get_circuit_breaker, "shared:model")
            assert waiting.wait(timeout=5)
        finally:
            release_factory.set()
        assert first.result(timeout=5) is second.result(timeout=5) is breaker

    factory.assert_called_once()


@pytest.mark.parametrize("late_error", [None, ProviderConnectionError, ProviderRateLimitError])
def test_resultado_atrasado_nao_interrompe_sondagem(
    monkeypatch, conversation, late_error
):
    current = [100.0]
    monkeypatch.setattr(
        "elion.core.recovery.circuit_breaker.monotonic", lambda: current[0]
    )
    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=30)
    executor = RecoveryExecutor(
        policy=RecoveryPolicy(max_retries=0),
        circuit_breakers={"shared:model": breaker},
    )
    old_entered, release_old = Event(), Event()
    probe_entered, release_probe = Event(), Event()

    def old_result(_):
        old_entered.set()
        assert release_old.wait(timeout=5)
        if late_error is not None:
            raise late_error("Falha atrasada")
        return ProviderResult("Resposta atrasada")

    def probe_result(_):
        probe_entered.set()
        assert release_probe.wait(timeout=5)
        return ProviderResult("Resposta da sondagem")

    old = FakeProvider("shared:model", [])
    old.generate_conversation_result = old_result
    probe = FakeProvider("shared:model", [])
    probe.generate_conversation_result = probe_result
    failing = FakeProvider("shared:model", [ProviderConnectionError("Falha atual")])
    blocked = FakeProvider("shared:model", ["Não deve executar"])

    with ThreadPoolExecutor(max_workers=2) as pool:
        old_call = pool.submit(executor.execute, [old], conversation)
        try:
            assert old_entered.wait(timeout=5)
            with pytest.raises(ProviderConnectionError, match="Falha atual"):
                executor.execute([failing], conversation)
            current[0] += 30
            probe_call = pool.submit(executor.execute, [probe], conversation)
            assert probe_entered.wait(timeout=5)
            release_old.set()

            if late_error is None:
                assert old_call.result(timeout=5).response == "Resposta atrasada"
            else:
                with pytest.raises(late_error, match="Falha atrasada"):
                    old_call.result(timeout=5)

            assert breaker.state is CircuitState.HALF_OPEN
            assert breaker.failure_count == 1
            with pytest.raises(LookupError, match="circuit breakers estão abertos"):
                executor.execute([blocked], conversation)
            assert blocked.calls == 0
        finally:
            release_old.set()
            release_probe.set()
        assert probe_call.result(timeout=5).response == "Resposta da sondagem"

    assert breaker.state is CircuitState.CLOSED
    assert breaker.failure_count == 0


def test_executor_prazo_expirado_libera_sondagem_half_open(conversation, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(
        "elion.core.recovery.circuit_breaker.monotonic",
        lambda: clock[0],
    )
    monkeypatch.setattr(
        "elion.core.recovery.executor.monotonic",
        lambda: clock[0],
    )
    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=30)
    breaker.record_failure()
    clock[0] += 30

    late = FakeProvider("shared:model", [])

    def late_result(_):
        late.calls += 1
        clock[0] += 1
        raise ProviderConnectionError("Falha atrasada")

    late.generate_conversation_result = late_result
    executor = RecoveryExecutor(
        policy=RecoveryPolicy(max_retries=1),
        circuit_breakers={"shared:model": breaker},
    )

    with pytest.raises(ProviderTimeoutError):
        executor.execute([late], conversation, deadline=131.0)

    assert late.calls == 1
    assert breaker.state is CircuitState.OPEN
    assert breaker.failure_count == 1

    clock[0] = 162.0
    recovery = FakeProvider("shared:model", ["Resposta recuperada"])

    result = executor.execute([recovery], conversation, deadline=200.0)

    assert result.response == "Resposta recuperada"
    assert recovery.calls == 1
    assert breaker.state is CircuitState.CLOSED
    assert breaker.failure_count == 0


def test_executor_registra_sondagem_antes_do_prazo_no_acquire_initial(
    conversation, monkeypatch
):
    clock = [100.0]
    monkeypatch.setattr(
        "elion.core.recovery.circuit_breaker.monotonic",
        lambda: clock[0],
    )
    monkeypatch.setattr(
        "elion.core.recovery.executor.monotonic",
        lambda: clock[0],
    )
    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=30)
    breaker.record_failure()
    clock[0] += 30

    original_acquire = breaker.acquire_request
    old_generations = []
    advanced = [False]

    def acquire_and_expire_deadline():
        generation = original_acquire()
        if generation is not None and not advanced[0]:
            advanced[0] = True
            old_generations.append(generation)
            clock[0] += 1
        return generation

    monkeypatch.setattr(breaker, "acquire_request", acquire_and_expire_deadline)

    late = FakeProvider("shared:model", ["Não deveria executar"])
    executor = RecoveryExecutor(
        policy=RecoveryPolicy(max_retries=1),
        circuit_breakers={"shared:model": breaker},
    )

    with pytest.raises(ProviderTimeoutError):
        executor.execute([late], conversation, deadline=131.0)

    assert advanced[0] is True
    assert late.calls == 0
    assert breaker.state is CircuitState.OPEN
    assert breaker.failure_count == 1

    clock[0] += 30
    recovery = FakeProvider("shared:model", ["Resposta recuperada"])

    result = executor.execute([recovery], conversation, deadline=200.0)

    assert result.response == "Resposta recuperada"
    assert recovery.calls == 1
    assert breaker.state is CircuitState.CLOSED
    assert breaker.failure_count == 0

    breaker.record_failure(old_generations[0])
    breaker.record_success(old_generations[0])
    assert breaker.state is CircuitState.CLOSED
    assert breaker.failure_count == 0


def test_executor_registra_sondagem_antes_do_prazo_no_retry(
    conversation, monkeypatch
):
    clock = [100.0]
    monkeypatch.setattr(
        "elion.core.recovery.circuit_breaker.monotonic",
        lambda: clock[0],
    )
    monkeypatch.setattr(
        "elion.core.recovery.executor.monotonic",
        lambda: clock[0],
    )
    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=30)

    original_acquire = breaker.acquire_request
    acquire_calls = [0]
    retry_advanced = [False]
    old_generations = []

    def acquire_retry_and_expire_deadline():
        acquire_calls[0] += 1
        if acquire_calls[0] == 1:
            return original_acquire()

        if not retry_advanced[0]:
            retry_advanced[0] = True
            clock[0] += 30
            generation = original_acquire()
            if generation is not None:
                old_generations.append(generation)
                clock[0] += 1
            return generation

        return original_acquire()

    monkeypatch.setattr(
        breaker, "acquire_request", acquire_retry_and_expire_deadline
    )

    primary = FakeProvider(
        "shared:model",
        [ProviderConnectionError("Falha atual")],
    )
    executor = RecoveryExecutor(
        policy=RecoveryPolicy(max_retries=1),
        circuit_breakers={"shared:model": breaker},
    )

    with pytest.raises(ProviderTimeoutError):
        executor.execute([primary], conversation, deadline=131.0)

    assert acquire_calls[0] == 2
    assert primary.calls == 1
    assert breaker.state is CircuitState.OPEN
    assert breaker.failure_count == 1

    clock[0] += 30
    recovery = FakeProvider("shared:model", ["Resposta recuperada"])

    result = executor.execute([recovery], conversation, deadline=200.0)

    assert result.response == "Resposta recuperada"
    assert recovery.calls == 1
    assert breaker.state is CircuitState.CLOSED
    assert breaker.failure_count == 0

    breaker.record_failure(old_generations[0])
    breaker.record_success(old_generations[0])
    assert breaker.state is CircuitState.CLOSED
    assert breaker.failure_count == 0
