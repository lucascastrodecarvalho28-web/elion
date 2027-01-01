"""Comandos e formatação da experiência de memória no Telegram (Fatia 2)."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Lock
from uuid import UUID

from elion.core.memory.authorizations import MemoryAuthorization
from elion.core.memory.enums import (
    AuthorizationOperation,
    AuthorizationStatus,
    InformationNature,
    MemoryCategory,
    MemoryStatus,
    SensitivityLevel,
    SourceType,
)
from elion.core.memory.proposals import MemoryProposalService
from elion.core.memory.sources import MemorySource


logger = logging.getLogger(__name__)

PENDING_AUTH_TTL = timedelta(hours=24)
SENSITIVE_REVALIDATION_DAYS = 90
SHORT_ID_LEN = 8
MAX_MEMORY_TEXT_LENGTH = 500

_SENSITIVE_FLAG_RE = re.compile(r"^--sensivel(?:\s+|$)", re.I)
_UNKNOWN_FLAG_RE = re.compile(r"^--[A-Za-z0-9]")
_CONFIRM_SENSITIVE_RE = re.compile(r"^SIM,\s*SALVAR\s+(\S+)\s*$")
_REVOKE_SENSITIVE_RE = re.compile(r"^SIM,\s*EXCLUIR\s+(\S+)\s*$")

# Heurística conservadora de primeira barreira contra segredos óbvios no /lembrar.
# Calibrada para não recusar placeholders curtos como "token: curto" ou "senha: fictícia".
# A trava principal continua sendo MemoryGovernance + save_memory + CHECK no banco.
_CREDENTIAL_PATTERNS = (
    re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bsk-[0-9A-Za-z\-_]{16,}\b"),
    re.compile(r"\bsk_(?:live|test)_[0-9A-Za-z]{16,}\b"),
    re.compile(r"\bxox[baprs]-[0-9A-Za-z\-]{10,}\b"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[0-9A-Za-z]{20,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{16,}\b", re.I),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b"),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:postgres|postgresql|mysql|redis)://[^:\s]+:[^@\s]+@", re.I),
    re.compile(r"\b\d{6,}:[A-Za-z0-9_\-]{25,}\b"),
)

_CREDENTIAL_ASSIGNMENT_RE = re.compile(
    r"\b(?:password|senha|api[_\- ]?key|secret|token)\s*[:=]\s*(\S+)",
    re.I,
)
_SAFE_PLACEHOLDERS = frozenset({
    "curto",
    "ficticia",
    "fictícia",
    "exemplo",
    "placeholder",
    "teste",
})

_CATEGORY_LABELS = {
    MemoryCategory.PREFERENCE: "Preferência",
    MemoryCategory.PROFILE: "Perfil",
    MemoryCategory.PROJECT: "Projeto",
    MemoryCategory.GOAL: "Objetivo",
    MemoryCategory.ROUTINE: "Rotina",
    MemoryCategory.KNOWLEDGE: "Conhecimento",
    MemoryCategory.RELATIONSHIP: "Relacionamento",
    MemoryCategory.FINANCIAL: "Financeiro",
    MemoryCategory.TASK_CONTEXT: "Contexto de tarefa",
}

_NATURE_LABELS = {
    InformationNature.EXPLICIT: "Declarada por você",
    InformationNature.INFERRED: "Inferida",
    InformationNature.RECURRING: "Recorrente",
}

_SENSITIVITY_LABELS = {
    SensitivityLevel.COMMON: "Comum",
    SensitivityLevel.PERSONAL: "Pessoal",
    SensitivityLevel.SENSITIVE: "Sensível",
    SensitivityLevel.CREDENTIALS: "Credenciais",
}

_SOURCE_LABELS = {
    SourceType.CONVERSATION: "Conversa no Telegram",
    SourceType.USER_INSTRUCTION: "Instrução direta",
    SourceType.EXTERNAL_CONTENT: "Conteúdo externo",
    SourceType.SYSTEM_EVENT: "Evento do sistema",
}


@dataclass(frozen=True)
class CommandReply:
    """Resposta de comando com efeito colateral opcional pós-entrega."""

    text: str
    on_sent: Callable[[], None] | None = None


@dataclass(frozen=True)
class _SnapshotEntry:
    memory_id: UUID
    version_id: UUID
    status: MemoryStatus


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def short_memory_id(memory_id: UUID | str) -> str:
    return str(memory_id)[:SHORT_ID_LEN]


def _looks_like_secret_value(raw_value: str) -> bool:
    value = raw_value.strip("'\",;.)]")
    if len(value) < 12 or value.lower() in _SAFE_PLACEHOLDERS:
        return False
    if len(value) >= 16:
        return True
    has_letter = any(ch.isalpha() for ch in value)
    has_digit_or_symbol = any(not ch.isalpha() for ch in value)
    return has_letter and has_digit_or_symbol


def looks_like_credential(text: str) -> bool:
    """Detecta padrões óbvios de credenciais sem registrar o conteúdo."""
    if not isinstance(text, str):
        return False
    if any(pattern.search(text) for pattern in _CREDENTIAL_PATTERNS):
        return True
    for match in _CREDENTIAL_ASSIGNMENT_RE.finditer(text):
        if _looks_like_secret_value(match.group(1)):
            return True
    return False


def format_used_memory_footer(used_memory_ids: tuple[str, ...] | list[str]) -> str:
    """Formata o rodapé discreto de transparência a partir dos IDs usados."""
    if not used_memory_ids:
        return ""
    short_ids = ", ".join(short_memory_id(item) for item in used_memory_ids)
    return f"_(Memória usada: {short_ids} — /memorias para ver)_"


def match_sensitive_phrase(text: str) -> tuple[str, str] | None:
    """Identifica frases exatas 'SIM, SALVAR <id>' ou 'SIM, EXCLUIR <id>'."""
    if not isinstance(text, str):
        return None
    stripped = text.strip()
    confirm_match = _CONFIRM_SENSITIVE_RE.match(stripped)
    if confirm_match:
        return ("confirm", confirm_match.group(1))
    revoke_match = _REVOKE_SENSITIVE_RE.match(stripped)
    if revoke_match:
        return ("revoke", revoke_match.group(1))
    return None


def _format_date(dt: datetime | None) -> str:
    if dt is None:
        return "data indisponível"
    return dt.astimezone(timezone.utc).strftime("%d/%m/%Y")


def _is_expired_active(memory, now: datetime) -> bool:
    return (
        memory.status == MemoryStatus.ACTIVE
        and memory.valid_until is not None
        and memory.valid_until <= now
    )


def _format_validity(memory, now: datetime | None = None) -> str:
    ref_now = now or _utc_now()
    if memory.valid_until is not None:
        if _is_expired_active(memory, ref_now):
            return (
                f" · Expirada em {_format_date(memory.valid_until)} "
                "(revalidação fora desta fatia)"
            )
        return f" · Validade até {_format_date(memory.valid_until)}"
    if memory.sensitivity == SensitivityLevel.SENSITIVE:
        return f" · Revalidação em {SENSITIVE_REVALIDATION_DAYS} dias após ativar"
    return ""


def _format_proposal_block(
    memory,
    version,
    sources,
    *,
    fallback_date: datetime | None = None,
) -> str:
    sid = short_memory_id(memory.memory_id)
    source_label = "Conversa no Telegram"
    if sources:
        source_label = _SOURCE_LABELS.get(sources[0].source_type, sources[0].source_type.value)
    date_ref = _format_date(version.created_at or fallback_date)
    category = _CATEGORY_LABELS.get(memory.category, memory.category.value)
    nature = _NATURE_LABELS.get(memory.nature, memory.nature.value)
    sensitivity = _SENSITIVITY_LABELS.get(memory.sensitivity, memory.sensitivity.value)

    if memory.sensitivity == SensitivityLevel.SENSITIVE:
        validity_line = f"Revalidação em {SENSITIVE_REVALIDATION_DAYS} dias após ativação"
        action_lines = (
            f"Esta memória é sensível. Para ativar exatamente esta versão, envie:\n"
            f"`SIM, SALVAR {sid}`\n"
            f"Para recusar: `/recusar {sid}`\n"
            f"Ignorar mantém pendente (nunca confirma) e expira em 24h."
        )
    else:
        validity_line = "Sem prazo"
        action_lines = (
            f"Para ativar: `/confirmar {sid}`\n"
            f"Para recusar: `/recusar {sid}`\n"
            f"Ignorar mantém pendente (nunca confirma) e expira em 24h."
        )

    return (
        f"**Proposta de memória (`{sid} · v{version.version_number}`)**\n"
        f'**Conteúdo:** "{version.content}"\n'
        f"**Origem:** {source_label} ({date_ref})\n"
        f"**Tipo:** {category} · {nature} · **Sensibilidade:** {sensitivity}\n"
        f"**Validade:** {validity_line}\n"
        f"{action_lines}"
    )


def _format_memory_detail(memory, version, sources, *, now: datetime) -> str:
    sid = short_memory_id(memory.memory_id)
    source_label = "Conversa no Telegram"
    source_desc = "origem não informada"
    if sources:
        source_label = _SOURCE_LABELS.get(
            sources[0].source_type,
            sources[0].source_type.value,
        )
        source_desc = sources[0].description or sources[0].source_reference or source_label
    date_ref = _format_date(version.created_at or memory.created_at)
    category = _CATEGORY_LABELS.get(memory.category, memory.category.value)
    nature = _NATURE_LABELS.get(memory.nature, memory.nature.value)
    sensitivity = _SENSITIVITY_LABELS.get(memory.sensitivity, memory.sensitivity.value)
    if memory.status == MemoryStatus.PENDING:
        status_label = "Pendente"
        action_line = (
            f"Para ativar: `SIM, SALVAR {sid}` · Para recusar: `/recusar {sid}`"
            if memory.sensitivity == SensitivityLevel.SENSITIVE
            else f"Para ativar: `/confirmar {sid}` · Para recusar: `/recusar {sid}`"
        )
    elif _is_expired_active(memory, now):
        status_label = "Expirada (fora do contexto)"
        action_line = (
            f"Para desativar: `SIM, EXCLUIR {sid}`"
            if memory.sensitivity == SensitivityLevel.SENSITIVE
            else f"Para desativar: `/revogar {sid}`"
        )
    else:
        status_label = "Ativa"
        action_line = (
            f"Para desativar: `SIM, EXCLUIR {sid}`"
            if memory.sensitivity == SensitivityLevel.SENSITIVE
            else f"Para desativar: `/revogar {sid}`"
        )

    validity = _format_validity(memory, now=now)
    return (
        f"**Detalhe da memória (`{sid} · v{version.version_number}`)**\n"
        f'**Conteúdo:** "{version.content}"\n'
        f"**Status:** {status_label}{validity}\n"
        f"**Origem:** {source_label} · {source_desc} ({date_ref})\n"
        f"**Tipo:** {category} · {nature} · **Sensibilidade:** {sensitivity}\n"
        f"{action_line}"
    )


class TelegramMemoryCommands:
    """Orquestra comandos de memória do Telegram sobre o motor da Fatia 1."""

    def __init__(
        self,
        *,
        memory_repository,
        authorization_repository,
        proposal_service: MemoryProposalService | None = None,
        clock=None,
    ):
        self.memory_repository = memory_repository
        self.authorization_repository = authorization_repository
        self.proposal_service = (
            proposal_service
            if proposal_service is not None
            else (
                MemoryProposalService(memory_repository)
                if memory_repository is not None
                else None
            )
        )
        self._clock = clock or _utc_now
        self._lock = Lock()
        self._active_snapshots: dict[UUID, dict[int, _SnapshotEntry]] = {}

    def _is_available(self) -> bool:
        return (
            self.memory_repository is not None
            and self.authorization_repository is not None
            and self.proposal_service is not None
        )

    @staticmethod
    def _unavailable_message() -> str:
        return "A Memória Global não está disponível neste ambiente no momento."

    @staticmethod
    def _confirmation_ref(telegram_user_id: int, message_id: int | None) -> str:
        suffix = message_id if message_id is not None else "sem-id"
        return f"telegram:{telegram_user_id}:{suffix}"

    def _store_snapshot(
        self,
        owner_id: UUID,
        entries: dict[int, _SnapshotEntry],
    ) -> None:
        with self._lock:
            self._active_snapshots[owner_id] = entries

    def _lookup_snapshot(self, owner_id: UUID, index: int) -> _SnapshotEntry | None:
        with self._lock:
            snapshot = self._active_snapshots.get(owner_id)
            if not snapshot:
                return None
            return snapshot.get(index)

    def _list_with_sources(
        self,
        owner_id: UUID,
        statuses: tuple[MemoryStatus, ...],
        *,
        include_expired_active: bool = False,
    ):
        try:
            return self.memory_repository.list_memories_with_sources(
                owner_id,
                statuses=statuses,
                include_expired_active=include_expired_active,
            )
        except TypeError:
            # Compatibilidade com dublês antigos sem include_expired_active.
            return self.memory_repository.list_memories_with_sources(
                owner_id,
                statuses=statuses,
            )

    def _find_auth_by_status(
        self,
        owner_id: UUID,
        resource_id: UUID,
        status: AuthorizationStatus,
    ) -> MemoryAuthorization | None:
        finder = getattr(
            self.authorization_repository,
            "find_save_authorization_by_status",
            None,
        )
        if finder is None:
            return None
        return finder(owner_id, resource_id, status)

    def _resume_expire_memory(
        self,
        owner_id: UUID,
        memory,
        authorization: MemoryAuthorization,
    ) -> str | None:
        sid = short_memory_id(memory.memory_id)
        try:
            self.memory_repository.expire_memory(
                memory.memory_id,
                owner_id,
                authorization.authorization_id,
            )
        except Exception as exc:
            logger.warning(
                "Falha ao expirar memória após expirar autorização (%s).",
                type(exc).__name__,
            )
            return (
                f"A autorização da proposta '{sid}' expirou, mas não foi "
                "possível concluir a expiração da memória agora. Tente novamente."
            )
        return None

    def _expire_pair(
        self,
        owner_id: UUID,
        memory,
        authorization: MemoryAuthorization,
    ) -> str | None:
        """Expira autorização e memória com tratamento explícito de falha parcial."""
        self.authorization_repository.expire_authorization(
            authorization.authorization_id,
            owner_id,
            expires_at=authorization.expires_at,
        )
        return self._resume_expire_memory(owner_id, memory, authorization)

    def _expire_if_due(
        self,
        owner_id: UUID,
        memory,
        authorization: MemoryAuthorization,
        now: datetime,
    ) -> tuple[bool, str | None]:
        if authorization.expires_at is None or authorization.expires_at > now:
            return False, None
        partial_error = self._expire_pair(owner_id, memory, authorization)
        return True, partial_error

    def _try_resume_partial_pending(
        self,
        owner_id: UUID,
        memory,
    ) -> tuple[str | None, str | None]:
        """Retoma estado parcial expired/denied quando a memória ainda está pending."""
        expired_auth = self._find_auth_by_status(
            owner_id,
            memory.memory_id,
            AuthorizationStatus.EXPIRED,
        )
        if expired_auth is not None:
            partial_err = self._resume_expire_memory(
                owner_id,
                memory,
                expired_auth,
            )
            return "expired", partial_err

        denied_auth = self._find_auth_by_status(
            owner_id,
            memory.memory_id,
            AuthorizationStatus.DENIED,
        )
        if denied_auth is not None:
            sid = short_memory_id(memory.memory_id)
            try:
                self.memory_repository.archive_memory(
                    memory.memory_id,
                    owner_id,
                    denied_auth.authorization_id,
                )
            except Exception as exc:
                logger.warning(
                    "Falha ao arquivar memória após recusa (%s).",
                    type(exc).__name__,
                )
                return (
                    "denied",
                    f"A recusa da proposta '{sid}' foi registrada, mas não foi "
                    "possível arquivar a memória agora. Tente novamente.",
                )
            return "denied", None

        revoked_auth = self._find_auth_by_status(
            owner_id,
            memory.memory_id,
            AuthorizationStatus.REVOKED,
        )
        if revoked_auth is not None:
            sid = short_memory_id(memory.memory_id)
            try:
                self.memory_repository.archive_revoked_pending_memory(
                    memory.memory_id,
                    owner_id,
                    revoked_auth.authorization_id,
                )
            except Exception as exc:
                logger.warning(
                    "Falha ao arquivar memória após compensação revogada (%s).",
                    type(exc).__name__,
                )
                return (
                    "revoked",
                    f"A autorização da proposta '{sid}' foi revogada, mas não foi "
                    "possível arquivar a memória agora. Tente novamente.",
                )
            return "revoked", None

        granted_auth = self._find_auth_by_status(
            owner_id,
            memory.memory_id,
            AuthorizationStatus.GRANTED,
        )
        if granted_auth is not None:
            return "granted", None

        return None, None

    def _resolve_by_status(
        self,
        owner_id: UUID,
        reference: str,
        status: MemoryStatus,
        *,
        allow_snapshot: bool = False,
        include_expired_active: bool = False,
    ):
        ref = reference.strip()
        if not ref:
            return None, "missing"

        # Número de lista tem menos de 8 dígitos; 8 caracteres é sempre ID curto.
        if allow_snapshot and ref.isdigit() and len(ref) < SHORT_ID_LEN:
            index = int(ref)
            snap = self._lookup_snapshot(owner_id, index)
            if snap is None or snap.status != status:
                return None, "snapshot_invalid"
            loaded = self.memory_repository.get_memory(snap.memory_id, owner_id)
            if (
                loaded is None
                or loaded[0].status != status
                or loaded[0].current_version_id != snap.version_id
            ):
                return None, "snapshot_changed"
            return loaded, "ok"

        items = self._list_with_sources(
            owner_id,
            (status,),
            include_expired_active=include_expired_active,
        )
        lowered = ref.lower()
        matches = [
            item
            for item in items
            if str(item[0].memory_id).lower().startswith(lowered)
        ]
        if not matches:
            return None, "not_found"
        if len(matches) > 1:
            return None, "ambiguous"
        return matches[0], "ok"

    def handle_propose(
        self,
        owner_id: UUID,
        raw_args: str,
        *,
        telegram_user_id: int,
    ) -> str:
        """Executa /lembrar [--sensivel] <texto>."""
        if not self._is_available():
            return self._unavailable_message()

        text = raw_args.strip()
        sensitivity = SensitivityLevel.COMMON
        flag_match = _SENSITIVE_FLAG_RE.match(text)
        if flag_match:
            sensitivity = SensitivityLevel.SENSITIVE
            text = text[flag_match.end():].strip()
        elif _UNKNOWN_FLAG_RE.match(text):
            return (
                "Opção desconhecida. Use `/lembrar <texto>` ou "
                "`/lembrar --sensivel <texto>`."
            )

        if not text:
            return (
                "Envie o texto que deseja lembrar. "
                "Exemplo: /lembrar Prefiro respostas curtas."
            )

        if len(text) > MAX_MEMORY_TEXT_LENGTH:
            return (
                f"O texto ultrapassou o limite de {MAX_MEMORY_TEXT_LENGTH} "
                "caracteres para uma memória."
            )

        if looks_like_credential(text):
            return (
                "Não posso salvar credenciais, senhas, chaves ou tokens "
                "como memória."
            )

        now = self._clock()
        source = MemorySource(
            owner_id=owner_id,
            source_type=SourceType.CONVERSATION,
            source_reference=f"telegram:{telegram_user_id}",
            description="Conversa no Telegram",
            created_at=now,
        )

        try:
            proposal = self.proposal_service.propose(
                owner_id=owner_id,
                content=text,
                category=MemoryCategory.PREFERENCE,
                nature=InformationNature.EXPLICIT,
                sensitivity=sensitivity,
                source=source,
                confidence=1.0,
            )
        except ValueError as exc:
            if "credencia" in str(exc).lower() or "credential" in str(exc).lower():
                return (
                    "Não posso salvar credenciais, senhas, chaves ou tokens "
                    "como memória."
                )
            return "Não foi possível criar a proposta de memória."

        authorization = MemoryAuthorization(
            owner_id=owner_id,
            resource_id=proposal.memory_id,
            operation=AuthorizationOperation.SAVE,
            target_version_id=proposal.version_id,
            created_at=now,
            expires_at=now + PENDING_AUTH_TTL,
        )
        self.authorization_repository.save_authorization(authorization)

        loaded = self.memory_repository.get_memory(proposal.memory_id, owner_id)
        if loaded is None:
            return "Não foi possível carregar a proposta criada."
        memory, version = loaded[0], loaded[1]
        return _format_proposal_block(memory, version, (source,), fallback_date=now)

    def handle_list(self, owner_id: UUID, raw_args: str) -> str:
        """Executa /memorias [pendentes | <id_curto>]."""
        if not self._is_available():
            return self._unavailable_message()

        arg = raw_args.strip()
        lowered = arg.lower()
        show_pending = lowered in {"pendentes", "pendente", "pending"}
        now = self._clock()

        if arg and not show_pending:
            items = self._list_with_sources(
                owner_id,
                (MemoryStatus.ACTIVE, MemoryStatus.PENDING),
                include_expired_active=True,
            )
            matches = [
                item
                for item in items
                if str(item[0].memory_id).lower().startswith(lowered)
            ]
            if not matches:
                return (
                    f"Não encontrei uma memória com o identificador '{arg}'. "
                    "Use /memorias ou /memorias pendentes para conferir."
                )
            if len(matches) > 1:
                return (
                    f"Mais de uma memória começa com '{arg}'. "
                    "Informe o identificador completo exibido em /memorias."
                )
            memory, version, sources = matches[0]
            sid = short_memory_id(memory.memory_id)
            if memory.status == MemoryStatus.PENDING:
                try:
                    auth = self.authorization_repository.find_pending_save_authorization(
                        owner_id,
                        memory.memory_id,
                    )
                except ValueError:
                    return (
                        f"Há mais de uma autorização pendente para a proposta '{sid}'. "
                        "Nenhuma alteração foi feita; crie uma nova proposta com /lembrar."
                    )
                if auth is not None:
                    expired, partial_err = self._expire_if_due(
                        owner_id,
                        memory,
                        auth,
                        now,
                    )
                    if expired:
                        if partial_err is not None:
                            return partial_err
                        return (
                            f"O prazo para confirmar a proposta '{sid}' expirou. "
                            "Ela não foi ativada; se ainda quiser salvar, crie uma nova "
                            "proposta com /lembrar."
                        )
                else:
                    resumed, partial_err = self._try_resume_partial_pending(
                        owner_id,
                        memory,
                    )
                    if resumed == "expired":
                        if partial_err is not None:
                            return partial_err
                        return (
                            f"O prazo para confirmar a proposta '{sid}' expirou. "
                            "Ela não foi ativada; se ainda quiser salvar, crie uma nova "
                            "proposta com /lembrar."
                        )
                    if resumed == "denied":
                        if partial_err is not None:
                            return partial_err
                        return (
                            f"Proposta `{sid}` recusada e arquivada. "
                            "Ela não será usada pelo ELION."
                        )
                    if resumed == "revoked":
                        if partial_err is not None:
                            return partial_err
                        return (
                            f"Proposta `{sid}` arquivada após revogação da autorização. "
                            "Ela não será usada pelo ELION."
                        )
                    if resumed == "granted":
                        confirm_cmd = (
                            f"SIM, SALVAR {sid}"
                            if memory.sensitivity == SensitivityLevel.SENSITIVE
                            else f"/confirmar {sid}"
                        )
                        return (
                            f"A proposta `{sid}` já teve a autorização concedida, mas a "
                            f"ativação ainda não foi concluída. Envie `{confirm_cmd}` "
                            "para tentar concluir."
                        )
            return _format_memory_detail(memory, version, sources, now=now)

        status = MemoryStatus.PENDING if show_pending else MemoryStatus.ACTIVE
        items = self._list_with_sources(
            owner_id,
            (status,),
            include_expired_active=not show_pending,
        )

        granted_pending_ids: set[UUID] = set()
        if show_pending:
            valid_items = []
            for item in items:
                memory = item[0]
                try:
                    auth = self.authorization_repository.find_pending_save_authorization(
                        owner_id,
                        memory.memory_id,
                    )
                except ValueError:
                    valid_items.append(item)
                    continue
                if auth is not None:
                    expired, partial_err = self._expire_if_due(
                        owner_id,
                        memory,
                        auth,
                        now,
                    )
                    if expired:
                        if partial_err is not None:
                            return partial_err
                        continue
                else:
                    resumed, partial_err = self._try_resume_partial_pending(
                        owner_id,
                        memory,
                    )
                    if resumed == "granted":
                        granted_pending_ids.add(memory.memory_id)
                        valid_items.append(item)
                        continue
                    if resumed is not None:
                        if partial_err is not None:
                            return partial_err
                        continue
                valid_items.append(item)
            items = valid_items

        if not items:
            if show_pending:
                return "Você não tem memórias pendentes no momento."
            self._store_snapshot(owner_id, {})
            return (
                "Você não tem memórias ativas no momento. "
                "Use /lembrar <texto> para propor uma."
            )

        lines = [
            "**Memórias pendentes:**" if show_pending else "**Memórias ativas:**"
        ]
        snapshot: dict[int, _SnapshotEntry] = {}

        for idx, (memory, version, sources) in enumerate(items, start=1):
            sid = short_memory_id(memory.memory_id)
            source_label = "Conversa no Telegram"
            source_desc = "origem não informada"
            if sources:
                source_label = _SOURCE_LABELS.get(
                    sources[0].source_type,
                    sources[0].source_type.value,
                )
                source_desc = sources[0].description or sources[0].source_reference or source_label
            date_ref = _format_date(version.created_at or memory.created_at)
            sensitivity = _SENSITIVITY_LABELS.get(
                memory.sensitivity,
                memory.sensitivity.value,
            )
            validity = _format_validity(memory, now=now)
            orphan_note = (
                " · Confirmação registrada (ativação pendente)"
                if memory.memory_id in granted_pending_ids
                else ""
            )

            lines.append(
                f'{idx}. `{sid}` (v{version.version_number}) — "{version.content}"\n'
                f"   Origem: {source_label} · {source_desc} · {date_ref} · "
                f"{sensitivity}{validity}{orphan_note}"
            )
            if not show_pending:
                snapshot[idx] = _SnapshotEntry(
                    memory_id=memory.memory_id,
                    version_id=version.version_id,
                    status=memory.status,
                )

        if show_pending:
            lines.append(
                "Para confirmar: `/confirmar <id>` "
                "(sensíveis exigem `SIM, SALVAR <id>`).\n"
                "Para recusar: `/recusar <id>`"
            )
        else:
            self._store_snapshot(owner_id, snapshot)
            lines.append(
                "Para desativar: `/revogar <id>` "
                "(sensíveis exigem `SIM, EXCLUIR <id>`).\n"
                "Para ver pendentes: `/memorias pendentes`"
            )

        return "\n".join(lines)

    def handle_confirm_reply(
        self,
        owner_id: UUID,
        reference: str,
        *,
        telegram_user_id: int,
        message_id: int | None,
        sensitive_phrase_used: bool = False,
    ) -> CommandReply:
        """Executa /confirmar <id> ou 'SIM, SALVAR <id>' com atualização pós-envio."""
        if not self._is_available():
            return CommandReply(self._unavailable_message())

        ref = reference.strip()
        if not ref:
            return CommandReply(
                "Informe o identificador da proposta. Exemplo: /confirmar a1b2c3d4"
            )

        loaded, status = self._resolve_by_status(
            owner_id,
            ref,
            MemoryStatus.PENDING,
            allow_snapshot=False,
        )
        if status == "ambiguous":
            return CommandReply(
                f"Mais de uma memória começa com '{ref}'. "
                "Informe o identificador completo exibido em /memorias pendentes."
            )
        if status != "ok" or loaded is None:
            return CommandReply(
                f"Não encontrei uma memória pendente com o identificador '{ref}'. "
                "Use /memorias pendentes para conferir."
            )

        memory, version, sources = loaded[0], loaded[1], loaded[2]
        sid = short_memory_id(memory.memory_id)

        if memory.sensitivity == SensitivityLevel.CREDENTIALS:
            return CommandReply(
                "Não posso salvar credenciais, senhas, chaves ou tokens "
                "como memória."
            )

        try:
            authorization = self.authorization_repository.find_pending_save_authorization(
                owner_id,
                memory.memory_id,
            )
        except ValueError:
            return CommandReply(
                f"Há mais de uma autorização pendente para a proposta '{sid}'. "
                "Nenhuma alteração foi feita; crie uma nova proposta com /lembrar."
            )

        if authorization is None:
            resumed, partial_err = self._try_resume_partial_pending(owner_id, memory)
            if resumed == "expired":
                return CommandReply(
                    partial_err
                    or f"O prazo para confirmar a proposta '{sid}' expirou. "
                    "Ela não foi ativada; se ainda quiser salvar, crie uma nova "
                    "proposta com /lembrar."
                )
            if resumed == "denied":
                return CommandReply(
                    partial_err
                    or f"Proposta `{sid}` recusada e arquivada. "
                    "Ela não será usada pelo ELION."
                )
            if resumed == "revoked":
                return CommandReply(
                    partial_err
                    or f"Proposta `{sid}` arquivada após revogação da autorização. "
                    "Ela não será usada pelo ELION."
                )
            if resumed == "granted":
                now = self._clock()
                granted_auth = self._find_auth_by_status(
                    owner_id,
                    memory.memory_id,
                    AuthorizationStatus.GRANTED,
                )
                if granted_auth is None:
                    return CommandReply(
                        f"Não encontrei a autorização concedida da proposta '{sid}'. "
                        "Nenhuma ativação foi feita."
                    )
                if (
                    granted_auth.expires_at is not None
                    and granted_auth.expires_at <= now
                ):
                    return CommandReply(
                        f"A autorização concedida da proposta '{sid}' já expirou. "
                        "Ela não foi ativada; crie uma nova proposta com /lembrar."
                    )
                if (
                    memory.sensitivity == SensitivityLevel.SENSITIVE
                    and not sensitive_phrase_used
                ):
                    return CommandReply(
                        "Esta memória é sensível. Para ativar, envie exatamente: "
                        f"SIM, SALVAR {sid}"
                    )
                if granted_auth.target_version_id is None:
                    return CommandReply(
                        f"A autorização concedida da proposta '{sid}' não está "
                        "vinculada a uma versão. Ela não foi ativada; crie uma "
                        "nova proposta com /lembrar."
                    )
                if granted_auth.target_version_id != memory.current_version_id:
                    return CommandReply(
                        f"A versão da autorização concedida da proposta '{sid}' "
                        "diverge da versão atual. Ela não foi ativada; crie uma "
                        "nova proposta com /lembrar."
                    )
                valid_until = (
                    now + timedelta(days=SENSITIVE_REVALIDATION_DAYS)
                    if memory.sensitivity == SensitivityLevel.SENSITIVE
                    else None
                )
                try:
                    self.memory_repository.activate_memory(
                        memory.memory_id,
                        owner_id,
                        granted_auth.authorization_id,
                        valid_until=valid_until,
                    )
                except Exception as exc:
                    logger.warning(
                        "Falha ao retomar ativação de memória já concedida (%s).",
                        type(exc).__name__,
                    )
                    return CommandReply(
                        f"A autorização da proposta '{sid}' já está concedida, "
                        "mas não foi possível ativar a memória agora. Tente novamente."
                    )
                return CommandReply(
                    f"Memória `{sid}` (v{version.version_number}) ativada. "
                    "Ela poderá ser usada nas próximas respostas.\n"
                    "Para ver ou desativar depois: `/memorias`"
                )
            return CommandReply(
                f"Não encontrei uma autorização pendente para a proposta '{sid}'. "
                "Crie uma nova proposta com /lembrar."
            )

        now = self._clock()
        expired, partial_err = self._expire_if_due(
            owner_id,
            memory,
            authorization,
            now,
        )
        if expired:
            return CommandReply(
                partial_err
                or f"O prazo para confirmar a proposta '{sid}' expirou. "
                "Ela não foi ativada; se ainda quiser salvar, crie uma nova "
                "proposta com /lembrar."
            )

        if (
            memory.sensitivity == SensitivityLevel.SENSITIVE
            and not sensitive_phrase_used
        ):
            return CommandReply(
                "Esta memória é sensível. Para ativar, envie exatamente: "
                f"SIM, SALVAR {sid}"
            )

        if authorization.target_version_id is None:
            return CommandReply(
                f"A autorização pendente da proposta '{sid}' não está vinculada "
                "a uma versão. Nenhuma alteração foi feita; crie uma nova "
                "proposta com /lembrar."
            )

        if authorization.target_version_id != memory.current_version_id:
            auth_id = authorization.authorization_id
            new_version_id = memory.current_version_id
            block = _format_proposal_block(
                memory,
                version,
                sources,
                fallback_date=now,
            )
            return CommandReply(
                text=(
                    "A versão desta proposta mudou desde a última exibição. "
                    "Confira novamente abaixo antes de confirmar:\n\n" + block
                ),
                on_sent=lambda: self.authorization_repository.update_pending_target_version(
                    auth_id,
                    owner_id,
                    new_version_id,
                ),
            )

        conf_ref = self._confirmation_ref(telegram_user_id, message_id)
        self.authorization_repository.grant_authorization(
            authorization.authorization_id,
            owner_id,
            conf_ref,
            target_version_id=authorization.target_version_id,
        )

        valid_until = (
            now + timedelta(days=SENSITIVE_REVALIDATION_DAYS)
            if memory.sensitivity == SensitivityLevel.SENSITIVE
            else None
        )
        try:
            self.memory_repository.activate_memory(
                memory.memory_id,
                owner_id,
                authorization.authorization_id,
                valid_until=valid_until,
            )
        except Exception as exc:
            logger.warning(
                "Falha ao ativar memória após grant (%s); tentando compensação.",
                type(exc).__name__,
            )
            try:
                self.authorization_repository.revoke_authorization(
                    authorization.authorization_id,
                    owner_id,
                )
            except Exception as comp_exc:
                logger.warning(
                    "Falha na compensação da autorização (%s).",
                    type(comp_exc).__name__,
                )
                return CommandReply(
                    f"Não foi possível ativar a memória '{sid}' e a autorização "
                    "permaneceu concedida. Nenhuma ativação silenciosa ocorreu; "
                    "crie uma nova proposta após revisão."
                )
            return CommandReply(
                f"Não foi possível ativar a memória '{sid}'. A autorização foi "
                "revogada automaticamente e a proposta permanece pendente."
            )

        return CommandReply(
            f"Memória `{sid}` (v{version.version_number}) ativada. "
            "Ela poderá ser usada nas próximas respostas.\n"
            "Para ver ou desativar depois: `/memorias`"
        )

    def handle_confirm(
        self,
        owner_id: UUID,
        reference: str,
        *,
        telegram_user_id: int,
        message_id: int | None,
        sensitive_phrase_used: bool = False,
    ) -> str:
        """Executa confirmação direta; TelegramInterface deve usar handle_confirm_reply."""
        reply = self.handle_confirm_reply(
            owner_id,
            reference,
            telegram_user_id=telegram_user_id,
            message_id=message_id,
            sensitive_phrase_used=sensitive_phrase_used,
        )
        if reply.on_sent is not None:
            reply.on_sent()
        return reply.text

    def handle_deny(
        self,
        owner_id: UUID,
        reference: str,
        *,
        telegram_user_id: int,
        message_id: int | None,
    ) -> str:
        """Executa /recusar <id>, retomando estados parciais denied/expired."""
        if not self._is_available():
            return self._unavailable_message()

        ref = reference.strip()
        if not ref:
            return "Informe o identificador da proposta. Exemplo: /recusar a1b2c3d4"

        loaded, status = self._resolve_by_status(
            owner_id,
            ref,
            MemoryStatus.PENDING,
            allow_snapshot=False,
        )
        if status == "ambiguous":
            return (
                f"Mais de uma memória começa com '{ref}'. "
                "Informe o identificador completo exibido em /memorias pendentes."
            )
        if status != "ok" or loaded is None:
            return (
                f"Não encontrei uma memória pendente com o identificador '{ref}'. "
                "Use /memorias pendentes para conferir."
            )

        memory = loaded[0]
        sid = short_memory_id(memory.memory_id)

        try:
            authorization = self.authorization_repository.find_pending_save_authorization(
                owner_id,
                memory.memory_id,
            )
        except ValueError:
            return (
                f"Há mais de uma autorização pendente para a proposta '{sid}'. "
                "Nenhuma alteração foi feita; crie uma nova proposta com /lembrar."
            )

        if authorization is None:
            resumed, partial_err = self._try_resume_partial_pending(owner_id, memory)
            if resumed == "expired":
                if partial_err is not None:
                    return partial_err
                return (
                    f"O prazo para a proposta '{sid}' já expirou. "
                    "Ela foi marcada como expirada (não recusada)."
                )
            if resumed == "denied":
                if partial_err is not None:
                    return partial_err
                return (
                    f"Proposta `{sid}` recusada e arquivada. "
                    "Ela não será usada pelo ELION."
                )
            if resumed == "revoked":
                if partial_err is not None:
                    return partial_err
                return (
                    f"Proposta `{sid}` arquivada após revogação da autorização. "
                    "Ela não será usada pelo ELION."
                )
            if resumed == "granted":
                return (
                    f"A proposta `{sid}` já teve a autorização concedida e aguarda "
                    "ativação. Nenhuma alteração foi feita."
                )
            return (
                f"Não encontrei uma autorização pendente para a proposta '{sid}'. "
                "Use /memorias pendentes para conferir."
            )

        now = self._clock()
        expired, partial_err = self._expire_if_due(
            owner_id,
            memory,
            authorization,
            now,
        )
        if expired:
            if partial_err is not None:
                return partial_err
            return (
                f"O prazo para a proposta '{sid}' já expirou. "
                "Ela foi marcada como expirada (não recusada)."
            )

        conf_ref = self._confirmation_ref(telegram_user_id, message_id)
        self.authorization_repository.deny_authorization(
            authorization.authorization_id,
            owner_id,
            conf_ref,
        )
        try:
            self.memory_repository.archive_memory(
                memory.memory_id,
                owner_id,
                authorization.authorization_id,
            )
        except Exception as exc:
            logger.warning(
                "Falha ao arquivar memória após recusa (%s).",
                type(exc).__name__,
            )
            return (
                f"A recusa da proposta '{sid}' foi registrada, mas não foi "
                "possível arquivar a memória agora. Tente novamente."
            )

        return (
            f"Proposta `{sid}` recusada e arquivada. "
            "Ela não será usada pelo ELION."
        )

    def handle_revoke(
        self,
        owner_id: UUID,
        reference: str,
        *,
        telegram_user_id: int,
        message_id: int | None,
        sensitive_phrase_used: bool = False,
    ) -> str:
        """Executa /revogar <id|n> ou 'SIM, EXCLUIR <id|n>'."""
        if not self._is_available():
            return self._unavailable_message()

        ref = reference.strip()
        if not ref:
            return "Informe o identificador da memória ativa. Exemplo: /revogar a1b2c3d4"

        loaded, status = self._resolve_by_status(
            owner_id,
            ref,
            MemoryStatus.ACTIVE,
            allow_snapshot=True,
            include_expired_active=True,
        )
        if status in {"snapshot_invalid", "snapshot_changed"}:
            return (
                "Sua lista de memórias mudou ou não está mais atual. "
                "Rode /memorias novamente antes de revogar pelo número."
            )
        if status == "ambiguous":
            return (
                f"Mais de uma memória começa com '{ref}'. "
                "Informe o identificador completo exibido em /memorias."
            )
        if status != "ok" or loaded is None:
            return (
                f"Não encontrei uma memória ativa com o identificador '{ref}'. "
                "Use /memorias para conferir."
            )

        memory = loaded[0]
        sid = short_memory_id(memory.memory_id)

        if (
            memory.sensitivity == SensitivityLevel.SENSITIVE
            and not sensitive_phrase_used
        ):
            return (
                "Esta memória é sensível. Para desativar, envie exatamente: "
                f"SIM, EXCLUIR {sid}"
            )

        conf_ref = self._confirmation_ref(telegram_user_id, message_id)
        self.memory_repository.revoke_memory(
            memory.memory_id,
            owner_id,
            conf_ref,
        )
        return (
            f"Memória `{sid}` desativada. Ela não será mais usada em novas "
            "respostas. Conversas antigas já salvas no chat não são alteradas."
        )
