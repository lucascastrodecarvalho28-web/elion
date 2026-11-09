from time import perf_counter
from elion.core.routing.model_router import ModelRouter
from elion.core.routing.task_profile import TaskProfile
from elion.core.task_interpreter import TaskInterpreter, TaskInterpretation

from elion.core.providers.base import BaseAIProvider
from elion.core.execution.metadata import ExecutionMetadata
from elion.core.usage.models import TokenUsage
from elion.core.usage.pricing_registry import PricingRegistry
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.config import create_conversation_storage
from elion.core.conversation.models import ConversationMessage

from elion.core.errors import (
    ProviderError,
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderResponseError,
)


class ElionAssistant:
    """Núcleo principal do assistente ELION."""

    MAX_MESSAGE_LENGTH = 4000

    def __init__(
        self,
        provider: BaseAIProvider | None = None,
        pricing_registry: PricingRegistry | None = None,
        model_router: ModelRouter | None = None,
        task_interpreter: TaskInterpreter | None = None,
        session_manager: SessionManager | None = None,
    ):
        self.provider = provider
        self.pricing_registry = pricing_registry
        self.model_router = model_router
        self.task_interpreter = task_interpreter or TaskInterpreter()
        self.session_manager = (
            session_manager
            if session_manager is not None
            else SessionManager(storage=create_conversation_storage())
        )
        self.last_task_interpretation: TaskInterpretation | None = None
        self.last_provider_id: str | None = None
        self.last_execution_metadata: ExecutionMetadata | None = None

    def process_message(
        self,
        message: str,
        task_profile: TaskProfile | None = None,
        user_id: str = "local-user",
        session_id: str | None = None,
    ) -> str:
        if not isinstance(message, str):
            return "Erro: a mensagem precisa ser um texto."

        message = message.strip()

        if not message:
            return "Por favor, envie uma mensagem."

        if len(message) > self.MAX_MESSAGE_LENGTH:
            return "Sua mensagem ultrapassou o limite de 4.000 caracteres."

        if not isinstance(user_id, str) or not user_id.strip():
            return "Erro: identificador do usuário inválido."

        try:
            session = (
                self.session_manager.get_or_create_main_session(user_id)
                if session_id is None
                else self.session_manager.get_session(user_id, session_id)
            )
        except (ValueError, LookupError):
            return "Não foi possível acessar esta sessão de conversa."

        self.last_task_interpretation = None

        if self.provider is None and self.model_router is None:
            return f"Recebi sua mensagem: {message}"

        started_at = perf_counter()
        execution_status = "error"
        execution_provider_id = None
        selected_provider = None

        try:
            if self.model_router is not None:
                if task_profile is not None:
                    profile = task_profile
                    self.last_task_interpretation = None
                else:
                    interpretation = self.task_interpreter.interpret(message)
                    self.last_task_interpretation = interpretation

                    # Sem fallback de IA nesta etapa: classificações incertas
                    # usam um perfil neutro, sem assumir capacidades.
                    profile = (
                        interpretation.profile
                        if not interpretation.needs_ai
                        else TaskProfile()
                    )

                selected_provider = self.model_router.select_for_task(profile)
            else:
                selected_provider = self.provider

            execution_provider_id = selected_provider.provider_id
            self.last_provider_id = execution_provider_id

            if hasattr(selected_provider, "last_usage"):
                selected_provider.last_usage = None

            history = self.session_manager.get_history(
                user_id,
                session.session_id,
            )

            conversation = [
                {"role": item.role, "content": item.content}
                for item in history
            ]
            conversation.append({"role": "user", "content": message})

            response = selected_provider.generate_conversation(conversation)

            if not isinstance(response, str) or not response.strip():
                raise ProviderResponseError(
                    "O provedor retornou uma resposta inválida."
                )

            self.session_manager.add_messages(
                user_id,
                session.session_id,
                [
                    ConversationMessage(role="user", content=message),
                    ConversationMessage(role="assistant", content=response),
                ],
            )

            execution_status = "success"
            return response

        except LookupError:
            return "Não foi possível encontrar um modelo de IA disponível para esta tarefa."

        except ProviderAuthenticationError:
            return "Não foi possível autenticar com o provedor de IA."

        except ProviderConnectionError:
            return "Não foi possível conectar ao provedor de IA."

        except ProviderTimeoutError:
            return "O provedor de IA demorou demais para responder."

        except ProviderRateLimitError:
            return "O provedor de IA atingiu o limite de requisições. Tente novamente mais tarde."

        except ProviderResponseError:
            return "O provedor de IA retornou uma resposta inválida."

        except ProviderError:
            return "Ocorreu um erro ao processar sua solicitação com o provedor de IA."
        finally:
            usage = getattr(selected_provider, "last_usage", None)
            input_tokens = getattr(usage, "input_tokens", None)
            output_tokens = getattr(usage, "output_tokens", None)

            if not isinstance(input_tokens, int) or isinstance(input_tokens, bool) or input_tokens < 0:
                input_tokens = None
            if not isinstance(output_tokens, int) or isinstance(output_tokens, bool) or output_tokens < 0:
                output_tokens = None

            estimated_cost = None
            if (
                self.pricing_registry is not None
                and execution_provider_id is not None
                and input_tokens is not None
                and output_tokens is not None
            ):
                try:
                    estimated_cost = self.pricing_registry.calculate(
                        execution_provider_id,
                        TokenUsage(
                            input_tokens=input_tokens,
                            output_tokens=output_tokens,
                        ),
                    )
                except (TypeError, ValueError):
                    estimated_cost = None

            self.last_execution_metadata = ExecutionMetadata(
                    provider_id=execution_provider_id,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    estimated_cost=estimated_cost,
                    duration_ms=max(0, int((perf_counter() - started_at) * 1000)),
                    status=execution_status,
                )


