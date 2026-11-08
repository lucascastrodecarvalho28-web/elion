from elion.core.assistant import ElionAssistant
from elion.core.providers.mock import MockAIProvider
from elion.core.routing.task_profile import TaskProfile
from elion.core.usage.models import TokenUsage


class RecordingRouter:
    def __init__(self, provider):
        self.provider = provider
        self.received_profile = None

    def select_for_task(self, profile):
        self.received_profile = profile
        return self.provider


class TrackingMockProvider(MockAIProvider):
    def generate_response(self, message):
        self.last_usage = TokenUsage(
            input_tokens=12,
            output_tokens=8,
        )
        return f"Resposta do provider selecionado: {message}"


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
        def select_for_task(self, profile):
            raise LookupError("Nenhum provider disponível.")

    assistant = ElionAssistant(model_router=EmptyRouter())

    response = assistant.process_message("Olá, ELION!")

    assert "Não foi possível encontrar um modelo" in response
    assert assistant.last_provider_id is None
    assert assistant.last_execution_metadata.provider_id is None
    assert assistant.last_execution_metadata.status == "error"
