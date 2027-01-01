import asyncio
import logging
from collections.abc import Callable
from uuid import UUID

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from elion.core.assistant import ElionAssistant
from elion.core.memory.authorization_repository import (
    MemoryAuthorizationRepository,
)
from elion.core.memory.identity_resolver import (
    resolve_telegram_identity,
)
from elion.core.memory.proposals import MemoryProposalService
from elion.interfaces.telegram_memory import (
    CommandReply,
    TelegramMemoryCommands,
    format_used_memory_footer,
    match_sensitive_phrase,
)


logger = logging.getLogger(__name__)


class WorkRejected(Exception):
    """O processo já está encerrando e não aceita outro trabalho."""


def parse_allowed_user_ids(value: str) -> frozenset[int]:
    """Converte IDs separados por vírgula em um conjunto imutável."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            "A lista de usuários autorizados não pode estar vazia."
        )

    entries = [item.strip() for item in value.split(",")]

    if any(not item for item in entries):
        raise ValueError("A lista contém um ID vazio ou inválido.")

    try:
        user_ids = frozenset(int(item) for item in entries)
    except ValueError as exc:
        raise ValueError(
            "A lista de usuários contém um ID inválido."
        ) from exc

    if any(user_id <= 0 for user_id in user_ids):
        raise ValueError("Os IDs autorizados precisam ser positivos.")

    return user_ids


def split_message(message: str, limit: int = 4096) -> list[str]:
    """Divide uma resposta em partes compatíveis com o Telegram."""
    if not isinstance(message, str):
        raise TypeError("A resposta precisa ser um texto.")

    if limit <= 0:
        raise ValueError("O limite precisa ser positivo.")

    parts: list[str] = []
    remaining = message

    while remaining:
        if len(remaining) <= limit:
            parts.append(remaining)
            break

        cut = max(
            remaining.rfind(" ", 0, limit),
            remaining.rfind("\n", 0, limit),
        )

        if cut <= 0:
            parts.append(remaining[:limit])
            remaining = remaining[limit:]
        else:
            parts.append(remaining[:cut])
            remaining = remaining[cut + 1:]

    return parts or [""]


class TelegramInterface:
    """Interface Telegram do ELION."""

    def __init__(
        self,
        assistant: ElionAssistant,
        allowed_user_ids: frozenset[int],
        identity_resolver: Callable[[str], UUID | None] | None = None,
        run_work=asyncio.to_thread,
        authorization_repository=None,
        proposal_service: MemoryProposalService | None = None,
    ):
        if not isinstance(assistant, ElionAssistant):
            raise TypeError("É necessário fornecer um ElionAssistant.")

        try:
            user_ids = frozenset(allowed_user_ids)
        except TypeError as exc:
            raise ValueError(
                "A lista de usuários autorizados é inválida."
            ) from exc

        if not user_ids:
            raise ValueError("Nenhum usuário autorizado foi configurado.")

        if any(
            not isinstance(user_id, int)
            or isinstance(user_id, bool)
            or user_id <= 0
            for user_id in user_ids
        ):
            raise ValueError("A lista contém IDs de usuário inválidos.")

        self.run_work = run_work
        self.assistant = assistant
        self.allowed_user_ids = user_ids
        self.identity_resolver = (
            identity_resolver
            if identity_resolver is not None
            else resolve_telegram_identity
        )
        memory_repo = getattr(assistant, "memory_repository", None)
        auth_repo = (
            authorization_repository
            if authorization_repository is not None
            else (
                MemoryAuthorizationRepository()
                if memory_repo is not None
                else None
            )
        )
        self.memory_commands = TelegramMemoryCommands(
            memory_repository=memory_repo,
            authorization_repository=auth_repo,
            proposal_service=proposal_service,
        )

    async def _authorize_and_resolve(self, update: Update):
        message = update.effective_message
        user = update.effective_user
        chat = update.effective_chat

        if message is None or user is None or chat is None:
            return None

        if chat.type != "private":
            return None

        if user.id not in self.allowed_user_ids:
            await message.reply_text("Acesso não autorizado.")
            return None

        text = message.text
        if not isinstance(text, str):
            return None

        try:
            internal_user_id = await self.run_work(
                self.identity_resolver,
                str(user.id),
            )
        except WorkRejected:
            return None
        except Exception:
            logger.exception(
                "Falha ao validar identidade do usuário Telegram."
            )
            await message.reply_text(
                "Não foi possível validar sua identidade no momento."
            )
            return None

        if internal_user_id is None:
            await message.reply_text(
                "Sua identidade ainda não está cadastrada no ELION."
            )
            return None

        return message, user, text, internal_user_id

    @staticmethod
    def _extract_command_args(text: str) -> str:
        parts = text.split(maxsplit=1)
        return parts[1] if len(parts) > 1 else ""

    async def _send_parts(self, message, text: str) -> bool:
        for part in split_message(text):
            try:
                await message.reply_text(part)
            except Exception:
                logger.exception(
                    "Não foi possível enviar a resposta ao Telegram."
                )
                return False
        return True

    async def _execute_memory_action(
        self,
        message,
        user,
        text: str,
        internal_user_id: UUID,
        action,
    ) -> None:
        try:
            reply = await self.run_work(
                action,
                internal_user_id,
                text,
                user.id,
                getattr(message, "message_id", None),
            )
        except WorkRejected:
            return
        except Exception:
            logger.exception(
                "Erro ao executar comando de memória no Telegram."
            )
            try:
                await message.reply_text(
                    "O ELION encontrou um erro ao processar o comando de memória."
                )
            except Exception:
                logger.exception(
                    "Não foi possível enviar a mensagem de erro ao Telegram."
                )
            return

        if isinstance(reply, CommandReply):
            reply_text = reply.text
            on_sent = reply.on_sent
        else:
            reply_text = reply
            on_sent = None

        delivered = await self._send_parts(message, reply_text)
        if delivered and on_sent is not None:
            try:
                await self.run_work(on_sent)
            except WorkRejected:
                return
            except Exception:
                logger.exception(
                    "Falha ao finalizar atualização pós-envio do comando de memória."
                )

    async def _run_memory_command(self, update: Update, action) -> None:
        authorized = await self._authorize_and_resolve(update)
        if authorized is None:
            return
        message, user, text, internal_user_id = authorized
        await self._execute_memory_action(
            message,
            user,
            text,
            internal_user_id,
            action,
        )

    async def handle_remember(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        await self._run_memory_command(
            update,
            lambda owner_id, text, tg_user_id, _msg_id: (
                self.memory_commands.handle_propose(
                    owner_id,
                    self._extract_command_args(text),
                    telegram_user_id=tg_user_id,
                )
            ),
        )

    async def handle_confirm(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        await self._run_memory_command(
            update,
            lambda owner_id, text, tg_user_id, msg_id: (
                self.memory_commands.handle_confirm_reply(
                    owner_id,
                    self._extract_command_args(text),
                    telegram_user_id=tg_user_id,
                    message_id=msg_id,
                    sensitive_phrase_used=False,
                )
            ),
        )

    async def handle_deny(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        await self._run_memory_command(
            update,
            lambda owner_id, text, tg_user_id, msg_id: (
                self.memory_commands.handle_deny(
                    owner_id,
                    self._extract_command_args(text),
                    telegram_user_id=tg_user_id,
                    message_id=msg_id,
                )
            ),
        )

    async def handle_memories(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        await self._run_memory_command(
            update,
            lambda owner_id, text, _tg_user_id, _msg_id: (
                self.memory_commands.handle_list(
                    owner_id,
                    self._extract_command_args(text),
                )
            ),
        )

    async def handle_revoke(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        await self._run_memory_command(
            update,
            lambda owner_id, text, tg_user_id, msg_id: (
                self.memory_commands.handle_revoke(
                    owner_id,
                    self._extract_command_args(text),
                    telegram_user_id=tg_user_id,
                    message_id=msg_id,
                    sensitive_phrase_used=False,
                )
            ),
        )

    async def handle_message(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        """Valida, processa e responde a uma mensagem privada."""

        authorized = await self._authorize_and_resolve(update)
        if authorized is None:
            return
        message, user, text, internal_user_id = authorized

        sensitive_action = match_sensitive_phrase(text)
        if sensitive_action is not None:
            kind, ref = sensitive_action
            action = (
                (
                    lambda owner_id, _text, tg_user_id, msg_id: (
                        self.memory_commands.handle_confirm_reply(
                            owner_id,
                            ref,
                            telegram_user_id=tg_user_id,
                            message_id=msg_id,
                            sensitive_phrase_used=True,
                        )
                    )
                )
                if kind == "confirm"
                else (
                    lambda owner_id, _text, tg_user_id, msg_id: (
                        self.memory_commands.handle_revoke(
                            owner_id,
                            ref,
                            telegram_user_id=tg_user_id,
                            message_id=msg_id,
                            sensitive_phrase_used=True,
                        )
                    )
                )
            )
            await self._execute_memory_action(
                message,
                user,
                text,
                internal_user_id,
                action,
            )
            return

        user_id = str(internal_user_id)

        try:
            # O núcleo mantém o lock da sessão até a thread concluir o turno,
            # mesmo que o handler seja cancelado durante a espera.
            result = await self.run_work(
                self.assistant.process_message_result,
                text,
                user_id=user_id,
                owner_id=internal_user_id,
            )

            response = result.response
            footer = format_used_memory_footer(result.used_memory_ids)
            if footer:
                response = f"{response}\n\n{footer}"

            parts = split_message(response)

        except WorkRejected:
            return
        except Exception:
            logger.exception(
                "Erro ao processar mensagem recebida pelo Telegram."
            )
            try:
                await message.reply_text(
                    "O ELION encontrou um erro ao processar sua mensagem."
                )
            except Exception:
                logger.exception(
                    "Não foi possível enviar a mensagem de erro ao Telegram."
                )
            return

        for part in parts:
            try:
                await message.reply_text(part)
            except Exception:
                logger.exception(
                    "Não foi possível enviar a resposta ao Telegram."
                )
                break


def create_telegram_application(
    assistant: ElionAssistant,
    token: str,
    allowed_user_ids: frozenset[int],
    *,
    identity_resolver: Callable[[str], UUID | None] | None = None,
    run_work=asyncio.to_thread,
    authorization_repository=None,
    proposal_service: MemoryProposalService | None = None,
) -> Application:
    """Monta a aplicação Telegram sem iniciar a conexão."""

    if not isinstance(token, str) or not token.strip():
        raise ValueError("O token do Telegram não foi configurado.")

    interface = TelegramInterface(
        assistant=assistant,
        allowed_user_ids=allowed_user_ids,
        identity_resolver=identity_resolver,
        run_work=run_work,
        authorization_repository=authorization_repository,
        proposal_service=proposal_service,
    )

    application = Application.builder().token(token).build()

    application.add_handler(CommandHandler("lembrar", interface.handle_remember))
    application.add_handler(CommandHandler("confirmar", interface.handle_confirm))
    application.add_handler(CommandHandler("recusar", interface.handle_deny))
    application.add_handler(CommandHandler("memorias", interface.handle_memories))
    application.add_handler(CommandHandler("revogar", interface.handle_revoke))
    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            interface.handle_message,
        )
    )

    return application
