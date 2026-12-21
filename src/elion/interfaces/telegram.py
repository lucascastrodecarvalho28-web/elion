import asyncio
import logging
from collections.abc import Callable
from uuid import UUID

from telegram import Update
from telegram.ext import (
    Application,
    ContextTypes,
    MessageHandler,
    filters,
)

from elion.core.assistant import ElionAssistant
from elion.core.memory.identity_resolver import (
    resolve_telegram_identity,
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

    async def handle_message(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        """Valida, processa e responde a uma mensagem privada."""

        message = update.effective_message
        user = update.effective_user
        chat = update.effective_chat

        if message is None or user is None or chat is None:
            return

        if chat.type != "private":
            return

        if user.id not in self.allowed_user_ids:
            await message.reply_text("Acesso não autorizado.")
            return

        text = message.text

        if not isinstance(text, str):
            return

        try:
            internal_user_id = await self.run_work(
                self.identity_resolver,
                str(user.id),
            )
        except WorkRejected:
            return
        except Exception:
            logger.exception(
                "Falha ao validar identidade do usuário Telegram."
            )
            await message.reply_text(
                "Não foi possível validar sua identidade no momento."
            )
            return

        if internal_user_id is None:
            await message.reply_text(
                "Sua identidade ainda não está cadastrada no ELION."
            )
            return

        user_id = str(internal_user_id)

        try:
            # O núcleo mantém o lock da sessão até a thread concluir o turno,
            # mesmo que o handler seja cancelado durante a espera.
            response = await self.run_work(
                self.assistant.process_message,
                text,
                user_id=user_id,
                owner_id=internal_user_id,
            )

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
) -> Application:
    """Monta a aplicação Telegram sem iniciar a conexão."""

    if not isinstance(token, str) or not token.strip():
        raise ValueError("O token do Telegram não foi configurado.")

    interface = TelegramInterface(
        assistant=assistant,
        allowed_user_ids=allowed_user_ids,
        identity_resolver=identity_resolver,
        run_work=run_work,
    )

    application = Application.builder().token(token).build()

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            interface.handle_message,
        )
    )

    return application
