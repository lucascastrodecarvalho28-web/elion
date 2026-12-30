"""Chat autenticado da ponte Android."""

from collections import deque
import hashlib
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from elion.core.assistant import ElionAssistant
from elion.interfaces.api.auth import authenticate
from elion.interfaces.api.auth_routes import error, read_proof, track_work
from elion.interfaces.api.pairing import PairingRegistry
from elion.interfaces.api.schemas import ChatRequest, ChatResponse, Proof


CHAT_LIMIT = 20
CHAT_WINDOW_SECONDS = 60


def _history_state(assistant, user_id: str):
    """Fotografia do histórico principal, ou None quando não é possível provar nada."""
    manager = getattr(assistant, "session_manager", None)
    if manager is None:
        return None
    try:
        session = manager.get_or_create_main_session(user_id)
        history = manager.get_history(user_id, session.session_id)
        return session.session_id, tuple(
            (item.role, item.content, getattr(item, "created_at", None))
            for item in history
        )
    except Exception:
        return None


def install_chat_route(app: FastAPI, registry: PairingRegistry | None) -> None:
    """Cota em memória: vale para um processo único; múltiplos workers exigiriam armazenamento compartilhado."""
    quota_lock = Lock()
    quota = {}

    def allowed(owner_id) -> bool:
        now = monotonic()
        with quota_lock:
            window = quota.setdefault(owner_id, deque())
            while window and window[0] <= now - CHAT_WINDOW_SECONDS:
                window.popleft()
            if len(window) >= CHAT_LIMIT:
                return False
            window.append(now)
            return True

    @app.post("/chat")
    @track_work
    def chat(request: Request):
        body = request.state.body
        if registry is None:
            return error(503)

        try:
            challenge, signature, _ = read_proof(request, Proof)
        except ValueError:
            return error(401)
        identity = authenticate(
            registry.storage, challenge, signature,
            method=request.method, path=request.scope["path"], body=body,
        )
        if identity is None or identity.owner_id != registry.owner_id:
            return error(401)
        if not allowed(identity.owner_id):
            return error(429)

        try:
            data = ChatRequest.model_validate_json(body)
        except ValueError:
            return error(400)
        request.state.log_request_id = str(data.request_id)
        message = data.message
        if not message.strip() or len(message) > ElionAssistant.MAX_MESSAGE_LENGTH:
            return error(400)

        body_hash = hashlib.sha256(body).digest()
        reservation = uuid4().hex
        state, cached_status, cached_response = registry.storage.reserve_chat(
            identity.owner_id, data.request_id, body_hash, reservation=reservation
        )
        if state == "conflict":
            request.state.log_outcome = "conflict"
            return error(409)
        if state == "replay":
            request.state.log_outcome = "replay"
            if cached_status == 200 and isinstance(cached_response, str):
                return JSONResponse(
                    ChatResponse(response=cached_response).model_dump(),
                    headers={"Cache-Control": "no-store"},
                )
            if cached_status == 502:
                return error(502)
            return error(500)

        # Uma única chamada por requisição, sem reenvio automático.
        assistant = app.state.assistant
        history_before = _history_state(assistant, identity.user_id)
        try:
            result = assistant.process_message_result(
                message,
                user_id=identity.user_id,
                owner_id=identity.owner_id,
            )
        except Exception:
            history_after = _history_state(assistant, identity.user_id)
            if (
                history_before is not None
                and history_after is not None
                and history_after == history_before
            ):
                # Comprovado que nada foi persistido: a chave pode ser reutilizada.
                registry.storage.release_chat(
                    identity.owner_id, data.request_id, reservation=reservation
                )
            # Resultado indeterminado: a reserva é preservada para virar estado
            # terminal unknown; reenvios recebem 409 sem reexecutar o turno.
            raise
        metadata = getattr(result, "execution_metadata", None)
        status = getattr(metadata, "status", None)
        if status == "error":
            # Falha do provedor ou ausência de modelo: detalhe interno não sai daqui.
            registry.storage.finish_chat(
                identity.owner_id, data.request_id, 502, None, reservation=reservation
            )
            return error(502)
        response = getattr(result, "response", None)
        if status != "success" or not isinstance(response, str) or not response.strip():
            registry.storage.release_chat(
                identity.owner_id, data.request_id, reservation=reservation
            )
            return error(500)
        registry.storage.finish_chat(
            identity.owner_id, data.request_id, 200, response, reservation=reservation
        )
        return JSONResponse(
            ChatResponse(response=response).model_dump(),
            headers={"Cache-Control": "no-store"},
        )
