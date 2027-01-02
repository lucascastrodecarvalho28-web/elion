import logging
from concurrent.futures import Future
from threading import Thread
from time import monotonic, perf_counter
from uuid import UUID
from elion.core.routing.model_router import ModelRouter
from elion.core.routing.task_profile import TaskProfile
from elion.core.task_interpreter import TaskInterpreter, TaskInterpretation

from elion.core.providers.base import BaseAIProvider, resolve_provider_timeout
from elion.core.providers.mock import MockAIProvider
from elion.core.execution.metadata import AssistantResult, ExecutionMetadata
from elion.core.usage.models import TokenUsage
from elion.core.usage.pricing_registry import PricingRegistry
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.config import create_conversation_storage
from elion.core.conversation.models import ConversationMessage
from elion.core.context.assembly import ContextAssembly
from elion.core.recovery.executor import DeadlineCoordinator, RecoveryExecutor

from elion.core.errors import (
    ProviderError,
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderResponseError,
)


logger = logging.getLogger(__name__)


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
        recovery_executor: RecoveryExecutor | None = None,
        context_assembly: ContextAssembly | None = None,
        memory_repository=None,
        provider_timeout_seconds: float | None = None,
        daily_guard=None,
        fallback_provider=None,
    ):
        if daily_guard is not None and model_router is not None:
            raise ValueError("daily_guard não é suportado com model_router.")

        self.provider = provider
        self.provider_timeout_seconds = resolve_provider_timeout(
            provider_timeout_seconds
        )
        self.pricing_registry = pricing_registry
        self.model_router = model_router
        self.daily_guard = daily_guard
        self.fallback_provider = (
            fallback_provider
            if fallback_provider is not None
            else (MockAIProvider() if daily_guard is not None else None)
        )
        self.task_interpreter = task_interpreter or TaskInterpreter()
        self.session_manager = (
            session_manager
            if session_manager is not None
            else SessionManager(storage=create_conversation_storage())
        )
        self.recovery_executor = recovery_executor or RecoveryExecutor()
        self.context_assembly = (
            context_assembly
            if context_assembly is not None
            else ContextAssembly()
        )
        self.memory_repository = memory_repository

    def process_message(
        self,
        message: str,
        task_profile: TaskProfile | None = None,
        user_id: str = "local-user",
        session_id: str | None = None,
        owner_id: UUID | None = None,
    ) -> str:
        """Processa a mensagem e retorna o texto para a interface."""
        return self.process_message_result(
            message, task_profile, user_id, session_id, owner_id
        ).response

    def process_message_result(
        self,
        message: str,
        task_profile: TaskProfile | None = None,
        user_id: str = "local-user",
        session_id: str | None = None,
        owner_id: UUID | None = None,
    ) -> AssistantResult:
        """Retorna o texto e os metadados desta chamada.

        Erros inesperados durante a execução são propagados com os
        metadados e a interpretação da requisição na própria exceção.
        """
        if not isinstance(message, str):
            return AssistantResult("Erro: a mensagem precisa ser um texto.")

        message = message.strip()

        if not message:
            return AssistantResult("Por favor, envie uma mensagem.")

        if len(message) > self.MAX_MESSAGE_LENGTH:
            return AssistantResult(
                "Sua mensagem ultrapassou o limite de 4.000 caracteres."
            )

        if not isinstance(user_id, str) or not user_id.strip():
            return AssistantResult("Erro: identificador do usuário inválido.")

        if owner_id is not None and not isinstance(owner_id, UUID):
            return AssistantResult("Erro: identificador do proprietário inválido.")

        try:
            session = (
                self.session_manager.get_or_create_main_session(user_id)
                if session_id is None
                else self.session_manager.get_session(user_id, session_id)
            )
        except (ValueError, LookupError):
            return AssistantResult(
                "Não foi possível acessar esta sessão de conversa."
            )

        if self.provider is None and self.model_router is None:
            return AssistantResult(
                f"Recebi sua mensagem: {message}",
                ExecutionMetadata(status="error"),
            )

        started_at = perf_counter()
        execution_status = "error"
        execution_provider_id = None
        selected_provider = None
        candidates = ()
        usage = None
        interpretation: TaskInterpretation | None = None
        unexpected_error = None
        used_memory_ids: tuple[str, ...] = ()
        guard_started = False
        guard_error = None

        try:
            if self.model_router is not None:
                if task_profile is not None:
                    profile = task_profile
                else:
                    interpretation = self.task_interpreter.interpret(message)

                    profile = (
                        interpretation.profile
                        if not interpretation.needs_ai
                        else TaskProfile()
                    )

                candidates = (
                    self.model_router.select_candidates_for_task_adaptive(
                        profile
                    )
                )

                if not candidates:
                    raise LookupError("Nenhum provider disponível.")

                selected_provider = candidates[0]
            else:
                selected_provider = self.provider
                candidates = (selected_provider,)

            if self.model_router is None:
                execution_provider_id = selected_provider.provider_id

            with self.session_manager.hold_turn(user_id, session.session_id):
                history = self.session_manager.get_history(
                    user_id,
                    session.session_id,
                )

                memories = ()
                memory_ids = ()
                if (
                    self.memory_repository is not None
                    and owner_id is not None
                ):
                    try:
                        active_memories = (
                            self.memory_repository.list_active_memories(
                                owner_id
                            )
                        )
                        memories = [
                            version.content
                            for _, version in active_memories
                        ]
                        memory_ids = [
                            str(memory.memory_id)
                            for memory, _ in active_memories
                        ]
                    except Exception:
                        logger.exception(
                            "Falha ao consultar memórias ativas."
                        )
                        memories = ()
                        memory_ids = ()

                conversation, used_memory_ids = (
                    self.context_assembly.assemble_with_memory_usage(
                        history,
                        message,
                        memories=memories,
                        memory_ids=memory_ids,
                    )
                )

                should_save = True

                if self.model_router is not None:
                    result = self._call_provider_with_timeout(
                        lambda deadline, coordinator: self.recovery_executor.execute(
                            candidates,
                            conversation,
                            deadline=deadline,
                            coordinator=coordinator,
                        )
                    )

                    response = result.response
                    execution_provider_id = result.provider_id

                    if not any(
                        candidate.provider_id == result.provider_id
                        for candidate in candidates
                    ):
                        raise ProviderResponseError(
                            "O executor retornou um provider desconhecido."
                        )
                    usage = result.usage
                else:
                    if self.daily_guard is not None:
                        guard_started = True
                        reason = self.daily_guard.try_reserve_call()
                        if reason is not None:
                            should_save = False
                            guard_error = reason
                            response = self._guard_fallback_response(
                                conversation,
                                self.daily_guard.limit_message(reason),
                            )
                            used_memory_ids = ()

                    if should_save:
                        try:
                            attempt = self._call_provider_with_timeout(
                                lambda _deadline, _coordinator: selected_provider.generate_conversation_result(
                                    conversation
                                )
                            )
                            response = attempt.response
                            usage = attempt.usage

                            if not isinstance(response, str) or not response.strip():
                                raise ProviderResponseError(
                                    "O provedor retornou uma resposta inválida."
                                )
                        except ProviderError as error:
                            if self.daily_guard is None:
                                raise
                            should_save = False
                            guard_error = type(error).__name__
                            error_usage = getattr(error, "elion_usage", None)
                            if error_usage is not None:
                                usage = error_usage
                            error_provider_id = getattr(
                                error, "elion_provider_id", None
                            )
                            if error_provider_id is not None:
                                execution_provider_id = error_provider_id
                            response = self._guard_fallback_response(
                                conversation,
                                f"{self._provider_error_response(error)} "
                                "Respondendo em modo simulado até a IA real voltar.",
                            )
                            used_memory_ids = ()

                if should_save:
                    self.session_manager.add_messages(
                        user_id,
                        session.session_id,
                        [
                            ConversationMessage(role="user", content=message),
                            ConversationMessage(role="assistant", content=response),
                        ],
                    )
                    execution_status = "success"

        except LookupError:
            response = "Não foi possível encontrar um modelo de IA disponível para esta tarefa."

        except ProviderError as error:
            usage = getattr(error, "elion_usage", usage)
            error_provider_id = getattr(error, "elion_provider_id", None)
            if error_provider_id is not None:
                execution_provider_id = error_provider_id
            response = self._provider_error_response(error)

        except Exception as error:
            usage = getattr(error, "elion_usage", usage)
            error_provider_id = getattr(error, "elion_provider_id", None)
            if error_provider_id is not None and any(
                candidate.provider_id == error_provider_id
                for candidate in candidates
            ):
                execution_provider_id = error_provider_id
            if self.daily_guard is not None and guard_started:
                guard_error = type(error).__name__
            unexpected_error = error
            raise

        finally:
            input_tokens = getattr(usage, "input_tokens", None)
            output_tokens = getattr(usage, "output_tokens", None)

            if (
                not isinstance(input_tokens, int)
                or isinstance(input_tokens, bool)
                or input_tokens < 0
            ):
                input_tokens = None

            if (
                not isinstance(output_tokens, int)
                or isinstance(output_tokens, bool)
                or output_tokens < 0
            ):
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

            metadata = ExecutionMetadata(
                provider_id=execution_provider_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost=estimated_cost,
                duration_ms=max(
                    0,
                    int((perf_counter() - started_at) * 1000),
                ),
                status=execution_status,
            )

            if self.daily_guard is not None and guard_started:
                self.daily_guard.record_turn(
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    estimated_cost=estimated_cost,
                    provider=getattr(selected_provider, "provider_name", None),
                    model=getattr(selected_provider, "model_name", None),
                    error=guard_error,
                )

            if unexpected_error is not None:
                unexpected_error.elion_execution_metadata = metadata
                unexpected_error.elion_task_interpretation = interpretation

        return AssistantResult(
            response,
            metadata,
            interpretation,
            used_memory_ids,
        )

    def _guard_fallback_response(self, conversation, notice: str) -> str:
        simulated = self.fallback_provider.generate_conversation(conversation)
        return f"{notice}\n\n{simulated}"

    def _call_provider_with_timeout(self, call):
        """Limita o turno ao prazo total; resultado atrasado é descartado."""
        deadline = monotonic() + self.provider_timeout_seconds
        coordinator = DeadlineCoordinator()
        future = Future()

        def run():
            try:
                future.set_result(call(deadline, coordinator))
            except BaseException as error:
                future.set_exception(error)

        worker = Thread(
            target=run,
            name="elion-provider-call",
            daemon=True,
        )
        worker.start()

        try:
            return future.result(timeout=max(0.0, deadline - monotonic()))
        except TimeoutError:
            coordinator.expire()
            raise ProviderTimeoutError(
                "Tempo limite excedido ao consultar o provedor de IA."
            ) from None

    @staticmethod
    def _provider_error_response(error: ProviderError) -> str:
        if isinstance(error, ProviderAuthenticationError):
            return "Não foi possível autenticar com o provedor de IA."

        if isinstance(error, ProviderConnectionError):
            return "Não foi possível conectar ao provedor de IA."

        if isinstance(error, ProviderTimeoutError):
            return "O provedor de IA demorou demais para responder."

        if isinstance(error, ProviderRateLimitError):
            return "O provedor de IA atingiu o limite de requisições. Tente novamente mais tarde."

        if isinstance(error, ProviderResponseError):
            return "O provedor de IA retornou uma resposta inválida."

        return "Ocorreu um erro ao processar sua solicitação com o provedor de IA."
