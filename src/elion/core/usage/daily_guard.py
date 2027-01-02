import json
import logging
import os
from datetime import date
from pathlib import Path
from threading import RLock


DEFAULT_DAILY_CALL_LIMIT = 50
DEFAULT_DAILY_TOKEN_LIMIT = 100_000
DAILY_CALL_LIMIT_ENV = "ELION_DAILY_CALL_LIMIT"
DAILY_TOKEN_LIMIT_ENV = "ELION_DAILY_TOKEN_LIMIT"
USAGE_STATE_PATH_ENV = "ELION_USAGE_STATE_PATH"
DEFAULT_USAGE_STATE_PATH = "data/elion_usage_daily.json"

DAILY_CALL_LIMIT_REASON = "daily_call_limit"
DAILY_TOKEN_LIMIT_REASON = "daily_token_limit"

logger = logging.getLogger("elion.usage")


def _parse_limit(name: str, default: int) -> int:
    raw = os.getenv(name)

    if raw is None or not raw.strip():
        return default

    try:
        value = int(raw.strip())
    except ValueError:
        raise ValueError(f"{name} precisa ser um número inteiro.") from None

    if value < 0:
        raise ValueError(f"{name} não pode ser negativo.")

    return value


def resolve_daily_limits() -> tuple[int, int]:
    """Retorna os tetos diários de chamadas e tokens lidos do ambiente."""
    calls = _parse_limit(DAILY_CALL_LIMIT_ENV, DEFAULT_DAILY_CALL_LIMIT)
    tokens = _parse_limit(DAILY_TOKEN_LIMIT_ENV, DEFAULT_DAILY_TOKEN_LIMIT)
    return calls, tokens


def resolve_state_path() -> str:
    configured = os.getenv(USAGE_STATE_PATH_ENV)

    if configured is None or not configured.strip():
        return DEFAULT_USAGE_STATE_PATH

    return str(Path(configured.strip()))


def _open_private(path: Path) -> int:
    flags = os.O_CREAT | os.O_WRONLY | os.O_TRUNC

    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW

    descriptor = os.open(path, flags, 0o600)

    try:
        if os.name != "nt":
            os.fchmod(descriptor, 0o600)
    except Exception:
        os.close(descriptor)
        raise

    return descriptor


def _write_state(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(path.name + ".tmp")
    descriptor = _open_private(temp_path)

    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    except Exception:
        try:
            temp_path.unlink()
        except OSError:
            pass
        raise


def _load_state(path: Path) -> dict | None:
    if not path.exists():
        return None

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError(
            "O arquivo de estado de uso diário de IA está inválido."
        ) from None

    if not isinstance(payload, dict):
        raise ValueError(
            "O arquivo de estado de uso diário de IA está inválido."
        )

    stored_date = payload.get("date")
    calls = payload.get("calls")
    tokens = payload.get("tokens")

    try:
        date.fromisoformat(stored_date)
    except (TypeError, ValueError):
        raise ValueError(
            "O arquivo de estado de uso diário de IA está inválido."
        ) from None

    if (
        not isinstance(calls, int)
        or isinstance(calls, bool)
        or calls < 0
        or not isinstance(tokens, int)
        or isinstance(tokens, bool)
        or tokens < 0
    ):
        raise ValueError(
            "O arquivo de estado de uso diário de IA está inválido."
        )

    return payload


class DailyUsageGuard:
    """Teto diário de chamadas e tokens ao provedor real de IA."""

    def __init__(
        self,
        max_calls: int,
        max_tokens: int,
        state_path: str | None = None,
        today=None,
    ):
        for name, value in (("max_calls", max_calls), ("max_tokens", max_tokens)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} precisa ser um número inteiro.")
            if value < 0:
                raise ValueError(f"{name} não pode ser negativo.")

        self.max_calls = max_calls
        self.max_tokens = max_tokens
        self.state_path = Path(
            state_path if state_path is not None else resolve_state_path()
        )
        self._today = today if today is not None else date.today
        self._lock = RLock()

        self._date = self._current_date()
        self._calls = 0
        self._tokens = 0

        loaded = _load_state(self.state_path)
        if loaded is not None and loaded["date"] == self._date:
            self._calls = loaded["calls"]
            self._tokens = loaded["tokens"]

    def _current_date(self) -> str:
        return self._today().isoformat()

    def _refresh_locked(self) -> None:
        current = self._current_date()
        if current != self._date:
            self._date = current
            self._calls = 0
            self._tokens = 0

    def _persist_locked(self) -> None:
        payload = {
            "date": self._date,
            "calls": self._calls,
            "tokens": self._tokens,
        }

        try:
            _write_state(self.state_path, payload)
        except OSError as error:
            logger.warning(
                "Não foi possível salvar o contador diário de uso de IA (%s); mantendo em memória.",
                type(error).__name__,
            )

    def try_reserve_call(self) -> str | None:
        """Reserva uma chamada real ou retorna o motivo do bloqueio."""
        with self._lock:
            self._refresh_locked()

            if self._calls >= self.max_calls:
                return DAILY_CALL_LIMIT_REASON

            if self._tokens >= self.max_tokens:
                return DAILY_TOKEN_LIMIT_REASON

            self._calls += 1
            self._persist_locked()
            return None

    def record_turn(
        self,
        *,
        input_tokens=None,
        output_tokens=None,
        estimated_cost=None,
        provider=None,
        model=None,
        error=None,
    ) -> None:
        """Soma os tokens reportados ao contador e emite o log de uso."""
        valid_input = (
            input_tokens
            if isinstance(input_tokens, int)
            and not isinstance(input_tokens, bool)
            and input_tokens >= 0
            else None
        )
        valid_output = (
            output_tokens
            if isinstance(output_tokens, int)
            and not isinstance(output_tokens, bool)
            and output_tokens >= 0
            else None
        )

        with self._lock:
            if self._current_date() == self._date:
                added = False
                if valid_input is not None:
                    self._tokens += valid_input
                    added = True
                if valid_output is not None:
                    self._tokens += valid_output
                    added = True

                if added:
                    self._persist_locked()

        self._emit_log(
            provider=provider,
            model=model,
            input_tokens=valid_input,
            output_tokens=valid_output,
            estimated_cost=estimated_cost,
            error=error,
        )

    def limit_message(self, reason: str) -> str:
        """Mensagem clara exibida ao usuário quando o teto é atingido."""
        with self._lock:
            self._refresh_locked()

            if reason == DAILY_CALL_LIMIT_REASON:
                return (
                    "Limite diário de chamadas de IA atingido "
                    f"({self._calls}/{self.max_calls}). "
                    "Respondendo em modo simulado até o próximo dia."
                )

            if reason == DAILY_TOKEN_LIMIT_REASON:
                return (
                    "Limite diário de tokens de IA atingido "
                    f"({self._tokens}/{self.max_tokens}). "
                    "Respondendo em modo simulado até o próximo dia."
                )

        raise ValueError("Motivo de bloqueio desconhecido.")

    @staticmethod
    def _emit_log(
        *,
        provider,
        model,
        input_tokens,
        output_tokens,
        estimated_cost,
        error,
    ) -> None:
        estimated_cost_text = (
            "null" if estimated_cost is None else estimated_cost
        )
        logger.info(
            "provider=%s model=%s input_tokens=%s output_tokens=%s "
            "estimated_cost=%s error=%s",
            provider,
            model,
            input_tokens,
            output_tokens,
            estimated_cost_text,
            error,
        )


def create_daily_guard_from_env(state_path: str | None = None) -> DailyUsageGuard:
    """Monta a guarda diária com os limites e o estado lidos do ambiente."""
    max_calls, max_tokens = resolve_daily_limits()
    return DailyUsageGuard(
        max_calls=max_calls,
        max_tokens=max_tokens,
        state_path=state_path,
    )
