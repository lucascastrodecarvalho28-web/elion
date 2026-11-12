import pytest

from unittest.mock import MagicMock, patch
import sys
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")

)

from elion.core.providers.base import BaseAIProvider
from elion.core.providers.mock import MockAIProvider
from elion.core.assistant import ElionAssistant
from elion.core.providers.factory import create_provider

from elion.core.providers.deepseek import DeepSeekAIProvider
from elion.core.errors import (
    ProviderError,
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderResponseError,
)


def test_mensagem_normal():
    assistant = ElionAssistant()

    resposta = assistant.process_message("Olá, ELION!")

    assert resposta == "Recebi sua mensagem: Olá, ELION!"


def test_mensagem_vazia():
    assistant = ElionAssistant()

    resposta = assistant.process_message("   ")

    assert resposta == "Por favor, envie uma mensagem."


def test_entrada_invalida():
    assistant = ElionAssistant()

    resposta = assistant.process_message(123)

    assert resposta == "Erro: a mensagem precisa ser um texto."






def test_provedor_abstrato_nao_pode_ser_instanciado():
    with pytest.raises(TypeError):
        BaseAIProvider()


def test_mock_provider():
    provider = MockAIProvider()

    resposta = provider.generate_response("Olá, ELION!")

    assert resposta == "Resposta simulada: Olá, ELION!"


def test_assistant_com_provedor():
    provider = MockAIProvider()
    assistant = ElionAssistant(provider=provider)

    resposta = assistant.process_message("Olá, ELION!")

    assert resposta == "Resposta simulada: Olá, ELION!"

def test_factory_cria_mock_provider():
    provider = create_provider("mock")

    assert isinstance(provider, MockAIProvider)


def test_factory_provedor_inexistente():
    with pytest.raises(ValueError):
        create_provider("inexistente")


def test_factory_nome_invalido():
    with pytest.raises(TypeError):
        create_provider(123)
def test_factory_cria_deepseek_provider():
    with patch.dict(
        "os.environ",
        {"DEEPSEEK_API_KEY": "chave-de-teste"},
        clear=True,
    ):
        with patch("elion.core.providers.deepseek.OpenAI") as openai_mock:
            provider = create_provider("deepseek")

            assert isinstance(provider, DeepSeekAIProvider)
            openai_mock.assert_called_once()


def test_deepseek_exige_api_key():
    with patch.dict("os.environ", {}, clear=True):
        with pytest.raises(ValueError, match="DEEPSEEK_API_KEY"):
            DeepSeekAIProvider()


def test_deepseek_configura_cliente_corretamente():
    with patch.dict(
        "os.environ",
        {"DEEPSEEK_API_KEY": "chave-de-teste"},
        clear=True,
    ):
        with patch("elion.core.providers.deepseek.OpenAI") as openai_mock:
            provider = DeepSeekAIProvider()

            openai_mock.assert_called_once_with(
                api_key="chave-de-teste",
                base_url="https://api.deepseek.com",
                timeout=30.0,
                max_retries=0,
            )

            assert provider.model == "deepseek-v4-pro"


def test_deepseek_gera_resposta_simulada():
    with patch.dict(
        "os.environ",
        {"DEEPSEEK_API_KEY": "chave-de-teste"},
        clear=True,
    ):
        with patch("elion.core.providers.deepseek.OpenAI") as openai_mock:
            cliente_falso = MagicMock()

            cliente_falso.chat.completions.create.return_value.choices = [
                MagicMock(
                    message=MagicMock(content="Olá! Sou o DeepSeek.")
                )
            ]

            openai_mock.return_value = cliente_falso

            provider = DeepSeekAIProvider()
            resposta = provider.generate_response("Olá, ELION!")

            assert resposta == "Olá! Sou o DeepSeek."

            cliente_falso.chat.completions.create.assert_called_once_with(
                model="deepseek-v4-pro",
                messages=[
                    {"role": "user", "content": "Olá, ELION!"}
                ],
                max_tokens=1024,
                extra_body={
                    "thinking": {"type": "disabled"}
                },
            )
def test_mensagem_acima_do_limite():
    assistant = ElionAssistant()
    mensagem = "A" * 4001
    resposta = assistant.process_message(mensagem)

    assert resposta == "Sua mensagem ultrapassou o limite de 4.000 caracteres."


@pytest.mark.parametrize(
    "erro,mensagem",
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
        (
            ProviderError,
            "Ocorreu um erro ao processar sua solicitação com o provedor de IA.",
        ),
    ],
)
def test_assistant_trata_erros_do_provedor(erro, mensagem):
    provider = MockAIProvider()
    provider.generate_response = MagicMock(side_effect=erro("Erro simulado"))

    assistant = ElionAssistant(provider=provider)

    assert assistant.process_message("Olá, ELION!") == mensagem


def test_assistant_registra_provider_id():
    provider = MockAIProvider()
    provider.provider_name = "teste"
    provider.model_name = "modelo-teste"

    assistant = ElionAssistant(provider=provider)
    assistant.process_message("Olá, ELION!")

    assert assistant.last_provider_id == "teste:modelo-teste"


def test_assistant_sem_provider_mantem_id_none():
    assistant = ElionAssistant()

    assistant.process_message("Olá, ELION!")

    assert assistant.last_provider_id is None


def test_assistant_registra_id_antes_de_chamar_provider():
    provider = MockAIProvider()
    provider.provider_name = "teste"
    provider.model_name = "modelo-teste"

    assistant = ElionAssistant(provider=provider)

    def verificar_id(message):
        assert assistant.last_provider_id == "teste:modelo-teste"
        return "Resposta de teste"

    provider.generate_response = verificar_id

    resposta = assistant.process_message("Olá, ELION!")

    assert resposta == "Resposta de teste"


def test_assistant_registra_metadados_com_tokens():
    provider = MockAIProvider()
    provider.provider_name = "teste"
    provider.model_name = "modelo-teste"
    provider.last_usage = None

    def responder(message):
        provider.last_usage = type(
            "Usage",
            (),
            {"input_tokens": 100, "output_tokens": 50},
        )()
        return "Resposta de teste"

    provider.generate_response = responder
    assistant = ElionAssistant(provider)

    resposta = assistant.process_message("Olá, ELION!")
    metadata = assistant.last_execution_metadata

    assert resposta == "Resposta de teste"
    assert metadata.provider_id == "teste:modelo-teste"
    assert metadata.input_tokens == 100
    assert metadata.output_tokens == 50
    assert metadata.estimated_cost is None
    assert metadata.duration_ms >= 0
    assert metadata.status == "success"


def test_assistant_registra_execucao_sem_metricas():
    provider = MockAIProvider()
    assistant = ElionAssistant(provider)

    assistant.process_message("Olá, ELION!")
    metadata = assistant.last_execution_metadata

    assert metadata.provider_id == provider.provider_id
    assert metadata.input_tokens is None
    assert metadata.output_tokens is None
    assert metadata.estimated_cost is None
    assert metadata.duration_ms >= 0
    assert metadata.status == "success"


def test_assistant_registra_metadados_em_falha():
    provider = MockAIProvider()
    provider.provider_name = "teste"
    provider.model_name = "modelo-teste"
    provider.last_usage = None

    def falhar(message):
        raise ProviderConnectionError("Falha simulada")

    provider.generate_response = falhar
    assistant = ElionAssistant(provider)

    resposta = assistant.process_message("Olá, ELION!")
    metadata = assistant.last_execution_metadata

    assert resposta == "Não foi possível conectar ao provedor de IA."
    assert metadata.provider_id == "teste:modelo-teste"
    assert metadata.status == "error"
    assert metadata.duration_ms >= 0


def test_assistant_nao_reaproveita_tokens_apos_falha():
    provider = MockAIProvider()
    provider.last_usage = type(
        "Usage",
        (),
        {"input_tokens": 500, "output_tokens": 200},
    )()

    def falhar(message):
        raise ProviderConnectionError("Falha simulada")

    provider.generate_response = falhar
    assistant = ElionAssistant(provider)

    assistant.process_message("Nova solicitação")
    metadata = assistant.last_execution_metadata

    assert metadata.status == "error"
    assert metadata.input_tokens is None
    assert metadata.output_tokens is None

def test_assistant_calcula_custo_com_preco_cadastrado():
    from elion.core.usage.models import ProviderPricing, TokenUsage
    from elion.core.usage.pricing_registry import PricingRegistry

    provider = MockAIProvider()
    provider.provider_name = "teste"
    provider.model_name = "modelo-teste"

    def responder(message):
        provider.last_usage = TokenUsage(1_000_000, 500_000)
        return "Resposta de teste"

    provider.generate_response = responder

    registry = PricingRegistry()
    registry.register(
        "teste:modelo-teste",
        ProviderPricing(1.32, 3.96),
    )

    assistant = ElionAssistant(provider, pricing_registry=registry)
    resposta = assistant.process_message("Olá")

    assert resposta == "Resposta de teste"
    assert assistant.last_execution_metadata.status == "success"
    assert assistant.last_execution_metadata.estimated_cost == pytest.approx(3.30)


def test_assistant_mantem_custo_none_sem_preco():
    from elion.core.usage.models import TokenUsage
    from elion.core.usage.pricing_registry import PricingRegistry

    provider = MockAIProvider()
    provider.provider_name = "teste"
    provider.model_name = "modelo-sem-preco"

    def responder(message):
        provider.last_usage = TokenUsage(100, 50)
        return "Resposta sem preço cadastrado"

    provider.generate_response = responder

    assistant = ElionAssistant(
        provider,
        pricing_registry=PricingRegistry(),
    )
    resposta = assistant.process_message("Olá")

    assert resposta == "Resposta sem preço cadastrado"
    assert assistant.last_execution_metadata.estimated_cost is None


def test_assistant_nao_falha_se_calculo_de_custo_der_erro():
    from elion.core.usage.models import ProviderPricing, TokenUsage
    from elion.core.usage.pricing_registry import PricingRegistry

    provider = MockAIProvider()
    provider.provider_name = "teste"
    provider.model_name = "modelo-teste"

    def responder(message):
        provider.last_usage = TokenUsage(100, 50)
        return "Resposta preservada"

    provider.generate_response = responder

    registry = PricingRegistry()
    registry.register(
        "teste:modelo-teste",
        ProviderPricing(1.0, 2.0),
    )

    def falhar(*args, **kwargs):
        raise ValueError("Falha simulada no cálculo")

    registry.calculate = falhar

    assistant = ElionAssistant(provider, pricing_registry=registry)
    resposta = assistant.process_message("Olá")

    assert resposta == "Resposta preservada"
    assert assistant.last_execution_metadata.status == "success"
    assert assistant.last_execution_metadata.estimated_cost is None

def test_deepseek_provider_identifica_provider_e_modelo():
    from unittest.mock import patch

    with patch.dict(
        "os.environ",
        {"DEEPSEEK_API_KEY": "chave-de-teste"},
        clear=True,
    ):
        with patch("elion.core.providers.deepseek.OpenAI"):
            provider = DeepSeekAIProvider()

    assert provider.provider_name == "deepseek"
    assert provider.model_name == "deepseek-v4-pro"
    assert provider.provider_id == "deepseek:deepseek-v4-pro"
    assert provider.model == provider.model_name


def test_assistant_utiliza_context_assembly_injetado():
    from elion.core.context.assembly import ContextAssembly

    provider = MockAIProvider()
    assembly = ContextAssembly(max_messages=1)
    assistant = ElionAssistant(
        provider=provider,
        context_assembly=assembly,
    )

    assert assistant.context_assembly is assembly


def test_assistant_envia_contexto_montado_ao_provider():
    from elion.core.context.assembly import ContextAssembly

    provider = MockAIProvider()
    received_messages = []

    def responder_conversa(messages):
        received_messages[:] = messages
        return "Resposta de teste"

    provider.generate_conversation = responder_conversa

    assistant = ElionAssistant(
        provider=provider,
        context_assembly=ContextAssembly(max_messages=3),
    )

    assistant.process_message("Pergunta 1")
    assistant.process_message("Pergunta 2")
    assistant.process_message("Pergunta atual")

    assert received_messages == [
        {"role": "user", "content": "Pergunta 2"},
        {"role": "assistant", "content": "Resposta de teste"},
        {"role": "user", "content": "Pergunta atual"},
    ]
