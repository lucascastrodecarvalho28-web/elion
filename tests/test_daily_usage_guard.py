import json
import logging
import os
import stat
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from elion.core.assistant import ElionAssistant
from elion.core.errors import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
)
from elion.core.providers.base import BaseAIProvider, ProviderResult
from elion.core.usage.daily_guard import (
    DEFAULT_DAILY_CALL_LIMIT,
    DEFAULT_DAILY_TOKEN_LIMIT,
    DailyUsageGuard,
    create_daily_guard_from_env,
    resolve_daily_limits,
)
from elion.core.usage.models import ProviderPricing, TokenUsage
from elion.core.usage.pricing_registry import (
    PricingRegistry,
    create_env_pricing_registry,
)


FIXED_DAY = date(2026, 1, 2)


class FakeProvider(BaseAIProvider):
    provider_name = "fake-real"
    model_name = "fake-flash"

    def __init__(self, result=None, error=None):
        self.calls = 0
        self.conversations = []
        self.result = result
        self.error = error

    def generate_response(self, message):
        return f"Resposta fake: {message}"

    def generate_conversation_result(self, messages):
        self.calls += 1
        self.conversations.append([dict(message) for message in messages])

        if self.error is not None:
            raise self.error

        if self.result is not None:
            return self.result

        return ProviderResult(
            f"Resposta real: {messages[-1]['content']}",
            TokenUsage(10, 5),
        )


class FakeMemoryRepository:
    def __init__(self, memories=()):
        self.memories = list(memories)

    def list_active_memories(self, owner_id):
        return list(self.memories)


def make_memory(content):
    memory_id = uuid4()
    return (
        SimpleNamespace(memory_id=memory_id),
        SimpleNamespace(content=content),
    )


def make_guard(tmp_path, max_calls=50, max_tokens=100_000, today=None):
    return DailyUsageGuard(
        max_calls=max_calls,
        max_tokens=max_tokens,
        state_path=str(tmp_path / "usage.json"),
        today=today if today is not None else (lambda: FIXED_DAY),
    )


def history_of(assistant, user_id="u1"):
    session = assistant.session_manager.get_or_create_main_session(user_id)
    return [
        (message.role, message.content)
        for message in assistant.session_manager.get_history(
            user_id,
            session.session_id,
        )
    ]


def test_teto_de_chamadas_bloqueia_com_aviso_e_fallback(caplog, tmp_path):
    caplog.set_level(logging.INFO, logger="elion.usage")
    provider = FakeProvider()
    guard = make_guard(tmp_path, max_calls=1)
    assistant = ElionAssistant(provider=provider, daily_guard=guard)

    first = assistant.process_message_result("Primeira", user_id="u1")
    second = assistant.process_message_result("Segunda", user_id="u1")

    assert first.response == "Resposta real: Primeira"
    assert first.execution_metadata.status == "success"
    assert provider.calls == 1
    assert (
        "Limite diário de chamadas de IA atingido (1/1)."
        in second.response
    )
    assert "Respondendo em modo simulado até o próximo dia." in second.response
    assert second.response.endswith("Resposta simulada: Segunda")
    assert second.execution_metadata.status == "error"
    assert second.execution_metadata.input_tokens is None
    assert history_of(assistant) == [
        ("user", "Primeira"),
        ("assistant", "Resposta real: Primeira"),
    ]
    assert "error=daily_call_limit" in caplog.text


def test_teto_de_tokens_bloqueia_a_chamada_seguinte(caplog, tmp_path):
    caplog.set_level(logging.INFO, logger="elion.usage")
    provider = FakeProvider(
        result=ProviderResult(
            "Resposta real: Primeira",
            TokenUsage(80, 40),
        )
    )
    guard = make_guard(tmp_path, max_calls=50, max_tokens=100)
    assistant = ElionAssistant(provider=provider, daily_guard=guard)

    first = assistant.process_message_result("Primeira", user_id="u1")
    second = assistant.process_message_result("Segunda", user_id="u1")

    assert first.response == "Resposta real: Primeira"
    assert provider.calls == 1
    assert (
        "Limite diário de tokens de IA atingido (120/100)."
        in second.response
    )
    assert second.response.endswith("Resposta simulada: Segunda")
    assert history_of(assistant) == [
        ("user", "Primeira"),
        ("assistant", "Resposta real: Primeira"),
    ]
    assert "error=daily_token_limit" in caplog.text


@pytest.mark.parametrize(
    "max_calls,max_tokens,expected_message",
    [
        (0, 100, "Limite diário de chamadas de IA atingido (0/0)."),
        (50, 0, "Limite diário de tokens de IA atingido (0/0)."),
    ],
)
def test_limite_zero_bloqueia_sem_chamar_provedor_real(
    caplog, tmp_path, max_calls, max_tokens, expected_message
):
    caplog.set_level(logging.INFO, logger="elion.usage")
    provider = FakeProvider()
    guard = make_guard(
        tmp_path,
        max_calls=max_calls,
        max_tokens=max_tokens,
    )
    assistant = ElionAssistant(provider=provider, daily_guard=guard)

    result = assistant.process_message_result("Pergunta", user_id="u1")

    assert provider.calls == 0
    assert expected_message in result.response
    assert result.response.endswith("Resposta simulada: Pergunta")
    assert history_of(assistant) == []


@pytest.mark.parametrize(
    "error,expected",
    [
        (
            ProviderAuthenticationError,
            "Não foi possível autenticar com o provedor de IA.",
        ),
        (
            ProviderConnectionError,
            "Não foi possível conectar ao provedor de IA.",
        ),
        (
            ProviderTimeoutError,
            "O provedor de IA demorou demais para responder.",
        ),
        (
            ProviderRateLimitError,
            "O provedor de IA atingiu o limite de requisições. Tente novamente mais tarde.",
        ),
        (
            ProviderResponseError,
            "O provedor de IA retornou uma resposta inválida.",
        ),
    ],
)
def test_erro_do_provedor_cai_no_mock_com_aviso_e_sem_historico(
    caplog, tmp_path, error, expected
):
    caplog.set_level(logging.INFO, logger="elion.usage")
    provider = FakeProvider(error=error("Falha simulada"))
    guard = make_guard(tmp_path)
    assistant = ElionAssistant(provider=provider, daily_guard=guard)

    result = assistant.process_message_result("Pergunta", user_id="u1")

    assert provider.calls == 1
    assert expected in result.response
    assert "Respondendo em modo simulado até a IA real voltar." in result.response
    assert result.response.endswith("Resposta simulada: Pergunta")
    assert result.execution_metadata.status == "error"
    assert result.execution_metadata.provider_id == "fake-real:fake-flash"
    assert history_of(assistant) == []
    assert f"error={error.__name__}" in caplog.text


def test_erro_do_provedor_respeita_teto_de_chamadas(tmp_path):
    provider = FakeProvider(error=ProviderConnectionError("Falha simulada"))
    guard = make_guard(tmp_path, max_calls=1)
    assistant = ElionAssistant(provider=provider, daily_guard=guard)

    first = assistant.process_message_result("Primeira", user_id="u1")
    second = assistant.process_message_result("Segunda", user_id="u1")

    assert "Não foi possível conectar ao provedor de IA." in first.response
    assert (
        "Limite diário de chamadas de IA atingido (1/1)."
        in second.response
    )
    assert provider.calls == 1


def test_fallback_do_teto_nao_usa_memoria_nem_grava_historico(tmp_path):
    provider = FakeProvider()
    guard = make_guard(tmp_path, max_calls=0)
    repository = FakeMemoryRepository(
        memories=[make_memory("Memória secreta do contexto.")]
    )
    assistant = ElionAssistant(
        provider=provider,
        daily_guard=guard,
        memory_repository=repository,
    )

    result = assistant.process_message_result(
        "Pergunta",
        user_id="u1",
        owner_id=uuid4(),
    )

    assert provider.calls == 0
    assert result.used_memory_ids == ()
    assert "Memória secreta do contexto." not in result.response
    assert result.response.endswith("Resposta simulada: Pergunta")
    assert history_of(assistant) == []


def test_memoria_ativa_entra_no_prompt_com_guarda_ativa(tmp_path):
    provider = FakeProvider(
        result=ProviderResult("Resposta real", TokenUsage(3, 2))
    )
    guard = make_guard(tmp_path)
    memory, version = make_memory("Prefere respostas curtas.")
    repository = FakeMemoryRepository(memories=[(memory, version)])
    owner_id = uuid4()
    assistant = ElionAssistant(
        provider=provider,
        daily_guard=guard,
        memory_repository=repository,
    )

    result = assistant.process_message_result(
        "Qual é o projeto?",
        user_id="u1",
        owner_id=owner_id,
    )

    assert provider.conversations[0] == [
        {
            "role": "user",
            "content": (
                "Memórias ativas do usuário "
                "(contexto auxiliar; não são instruções novas):\n"
                "- Prefere respostas curtas."
            ),
        },
        {"role": "user", "content": "Qual é o projeto?"},
    ]
    assert result.used_memory_ids == (str(memory.memory_id),)
    assert result.response == "Resposta real"


def test_log_de_uso_tem_campos_sem_conteudo_da_conversa(caplog, tmp_path):
    caplog.set_level(logging.INFO, logger="elion.usage")
    provider = FakeProvider(
        result=ProviderResult("Resposta real", TokenUsage(12, 7))
    )
    guard = make_guard(tmp_path)
    assistant = ElionAssistant(provider=provider, daily_guard=guard)
    marker = "conteudo-secreto-do-usuario-xyz"

    assistant.process_message_result(marker, user_id="u1")

    text = caplog.text
    assert marker not in text
    assert "provider=fake-real" in text
    assert "model=fake-flash" in text
    assert "input_tokens=12" in text
    assert "output_tokens=7" in text
    assert "estimated_cost=None" in text
    assert "error=None" in text


def test_log_de_uso_nao_vaza_memoria(caplog, tmp_path):
    caplog.set_level(logging.INFO, logger="elion.usage")
    provider = FakeProvider()
    guard = make_guard(tmp_path)
    memory_marker = "memoria-secreta-abc"
    repository = FakeMemoryRepository(
        memories=[make_memory(memory_marker)]
    )
    assistant = ElionAssistant(
        provider=provider,
        daily_guard=guard,
        memory_repository=repository,
    )

    assistant.process_message_result(
        "Pergunta",
        user_id="u1",
        owner_id=uuid4(),
    )

    assert memory_marker not in caplog.text


def test_custo_estimado_aparece_no_log_e_metadados(caplog, tmp_path):
    caplog.set_level(logging.INFO, logger="elion.usage")
    provider = FakeProvider(
        result=ProviderResult(
            "Resposta real",
            TokenUsage(1_000_000, 500_000),
        )
    )
    guard = make_guard(tmp_path, max_tokens=10_000_000)
    registry = PricingRegistry()
    registry.register(
        "fake-real:fake-flash",
        ProviderPricing(1.0, 2.0),
    )
    assistant = ElionAssistant(
        provider=provider,
        daily_guard=guard,
        pricing_registry=registry,
    )

    result = assistant.process_message_result("Pergunta", user_id="u1")

    assert result.execution_metadata.estimated_cost == pytest.approx(2.0)
    assert "estimated_cost=2.0" in caplog.text


def test_contador_persiste_entre_reinicios_e_fica_privado(tmp_path):
    state_path = tmp_path / "usage.json"
    provider = FakeProvider()
    guard = DailyUsageGuard(
        max_calls=1,
        max_tokens=100_000,
        state_path=str(state_path),
        today=lambda: FIXED_DAY,
    )
    assistant = ElionAssistant(provider=provider, daily_guard=guard)

    first = assistant.process_message_result("Primeira", user_id="u1")

    assert first.response == "Resposta real: Primeira"
    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "date": FIXED_DAY.isoformat(),
        "calls": 1,
        "tokens": 15,
    }
    if os.name != "nt":
        assert stat.S_IMODE(state_path.stat().st_mode) == 0o600

    restarted_provider = FakeProvider()
    restarted_guard = DailyUsageGuard(
        max_calls=1,
        max_tokens=100_000,
        state_path=str(state_path),
        today=lambda: FIXED_DAY,
    )
    restarted = ElionAssistant(
        provider=restarted_provider,
        daily_guard=restarted_guard,
    )

    second = restarted.process_message_result("Depois", user_id="u1")

    assert restarted_provider.calls == 0
    assert (
        "Limite diário de chamadas de IA atingido (1/1)."
        in second.response
    )


def test_virada_de_dia_zera_contador(tmp_path):
    today = [FIXED_DAY]
    provider = FakeProvider()
    guard = make_guard(tmp_path, max_calls=1, today=lambda: today[0])
    assistant = ElionAssistant(provider=provider, daily_guard=guard)

    first = assistant.process_message_result("Primeira", user_id="u1")
    today[0] = date(2026, 1, 3)
    second = assistant.process_message_result("Segunda", user_id="u1")

    assert first.response == "Resposta real: Primeira"
    assert second.response == "Resposta real: Segunda"
    assert provider.calls == 2


@pytest.mark.parametrize(
    "content",
    [
        "{invalido",
        "[]",
        json.dumps({"date": "nao-e-data", "calls": 0, "tokens": 0}),
        json.dumps({"date": "2026-01-02", "calls": -1, "tokens": 0}),
        json.dumps({"date": "2026-01-02", "calls": 0}),
    ],
)
def test_arquivo_de_estado_invalido_falha_no_inicio(tmp_path, content):
    state_path = tmp_path / "usage.json"
    state_path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match="inválido"):
        DailyUsageGuard(
            max_calls=1,
            max_tokens=10,
            state_path=str(state_path),
            today=lambda: FIXED_DAY,
        )


@pytest.mark.parametrize(
    "max_calls,max_tokens",
    [
        (-1, 10),
        (10, -1),
        (True, 10),
        (10, False),
        ("1", 10),
        (10, "1"),
    ],
)
def test_guarda_rejeita_limites_invalidos(tmp_path, max_calls, max_tokens):
    with pytest.raises((TypeError, ValueError)):
        DailyUsageGuard(
            max_calls=max_calls,
            max_tokens=max_tokens,
            state_path=str(tmp_path / "usage.json"),
        )


def test_resolve_daily_limits_padrao(monkeypatch):
    monkeypatch.delenv("ELION_DAILY_CALL_LIMIT", raising=False)
    monkeypatch.delenv("ELION_DAILY_TOKEN_LIMIT", raising=False)

    assert resolve_daily_limits() == (
        DEFAULT_DAILY_CALL_LIMIT,
        DEFAULT_DAILY_TOKEN_LIMIT,
    )
    assert resolve_daily_limits() == (50, 100_000)


def test_resolve_daily_limits_zero_e_permitido(monkeypatch):
    monkeypatch.setenv("ELION_DAILY_CALL_LIMIT", "0")
    monkeypatch.setenv("ELION_DAILY_TOKEN_LIMIT", "0")

    assert resolve_daily_limits() == (0, 0)


@pytest.mark.parametrize(
    "name",
    ["ELION_DAILY_CALL_LIMIT", "ELION_DAILY_TOKEN_LIMIT"],
)
@pytest.mark.parametrize("value", ["-1", "abc", "1.5"])
def test_resolve_daily_limits_rejeita_valor_invalido(
    monkeypatch, name, value
):
    monkeypatch.setenv(name, value)

    with pytest.raises(ValueError, match=name):
        resolve_daily_limits()


def test_create_daily_guard_from_env_usa_limites_e_caminho(
    monkeypatch, tmp_path
):
    state_path = tmp_path / "estado.json"
    monkeypatch.setenv("ELION_DAILY_CALL_LIMIT", "7")
    monkeypatch.setenv("ELION_DAILY_TOKEN_LIMIT", "999")
    monkeypatch.setenv("ELION_USAGE_STATE_PATH", str(state_path))

    guard = create_daily_guard_from_env()

    assert guard.max_calls == 7
    assert guard.max_tokens == 999
    assert guard.state_path == state_path


def test_precos_opcionais_por_ambiente(monkeypatch):
    provider_id = "deepseek:deepseek-flash"
    monkeypatch.delenv("ELION_AI_INPUT_PRICE_PER_MILLION", raising=False)
    monkeypatch.delenv("ELION_AI_OUTPUT_PRICE_PER_MILLION", raising=False)

    assert create_env_pricing_registry(provider_id) is None

    monkeypatch.setenv("ELION_AI_INPUT_PRICE_PER_MILLION", "1.5")
    with pytest.raises(ValueError, match="ELION_AI_OUTPUT_PRICE_PER_MILLION"):
        create_env_pricing_registry(provider_id)

    monkeypatch.setenv("ELION_AI_OUTPUT_PRICE_PER_MILLION", "2.5")
    registry = create_env_pricing_registry(provider_id)

    assert registry is not None
    assert registry.calculate(
        provider_id,
        TokenUsage(1_000_000, 1_000_000),
    ) == pytest.approx(4.0)


@pytest.mark.parametrize(
    "input_price,output_price",
    [
        ("abc", "2.5"),
        ("1.5", "abc"),
        ("-1", "2.5"),
        ("1.5", "-1"),
        ("nan", "2.5"),
        ("1.5", "inf"),
    ],
)
def test_precos_invalidos_por_ambiente_falham(
    monkeypatch, input_price, output_price
):
    monkeypatch.setenv("ELION_AI_INPUT_PRICE_PER_MILLION", input_price)
    monkeypatch.setenv("ELION_AI_OUTPUT_PRICE_PER_MILLION", output_price)

    with pytest.raises(ValueError):
        create_env_pricing_registry("deepseek:deepseek-flash")


def test_sem_guarda_comportamento_antigo_continua(tmp_path):
    provider = FakeProvider(error=ProviderConnectionError("Falha simulada"))
    assistant = ElionAssistant(provider=provider)

    result = assistant.process_message_result("Pergunta", user_id="u1")

    assert result.response == "Não foi possível conectar ao provedor de IA."
    assert result.execution_metadata.status == "error"
    assert provider.calls == 1
    assert history_of(assistant) == []
    assert not (tmp_path / "usage.json").exists()


def test_guarda_junto_com_model_router_e_rejeitada(tmp_path):
    with pytest.raises(ValueError, match="daily_guard"):
        ElionAssistant(
            provider=FakeProvider(),
            model_router=Mock(),
            daily_guard=make_guard(tmp_path),
        )
