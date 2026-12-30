"""Provas elion-v1 em cabeçalhos X-Elion-* com valores binários em hexadecimal."""

import asyncio
import json
import logging
import sqlite3
from collections import deque
from concurrent.futures import Future
from datetime import datetime, timezone
from functools import wraps
from typing import TypeVar
from time import monotonic
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from elion.interfaces.api.auth import authenticate, signed_message, verify
from elion.interfaces.api.auth_storage import Challenge
from elion.interfaces.api.pairing import PairingRegistry
from elion.interfaces.api.schemas import CheckBody, PairChallenge, PairProof, Proof, challenge_input


ACCESS_LOGGER = logging.getLogger("elion.api.access")
ALLOWED_ROUTES = frozenset({
    "/health",
    "/auth/challenge",
    "/auth/pair",
    "/auth/check",
    "/chat",
})
MAX_BODY = 8192
ProofType = TypeVar("ProofType", bound=Proof)
DEFAULT_ERROR = ("request_rejected", "Requisição recusada.")
ERRORS = {
    400: ("invalid_request", "Requisição inválida."),
    401: ("unauthorized", "Autenticação recusada."),
    404: ("not_found", "Rota inexistente."),
    405: ("method_not_allowed", "Método inválido."),
    409: ("conflict", "Requisição em conflito."),
    413: ("payload_too_large", "Corpo muito grande."),
    422: ("invalid_request", "Requisição inválida."),
    429: ("rate_limited", "Limite de tentativas atingido."),
    500: ("internal_error", "Erro interno."),
    502: ("provider_unavailable", "Não foi possível obter resposta do provedor de IA."),
    503: ("service_unavailable", "Serviço indisponível."),
}


def error(status: int) -> JSONResponse:
    code, detail = ERRORS.get(status, DEFAULT_ERROR)
    return JSONResponse(
        {"code": code, "detail": detail},
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


def log_request_event(
    *,
    method: str,
    path: str,
    status: int | None,
    started: float,
    code: str | None = None,
    request_id: str | None = None,
    outcome: str | None = None,
    response=None,
) -> None:
    """Emite um único evento JSON estruturado por requisição; nunca falha a requisição."""
    try:
        route = path if path in ALLOWED_ROUTES else "other"
        resolved_code = code
        if (
            resolved_code is None
            and status is not None
            and status >= 400
        ):
            if isinstance(response, JSONResponse) and response.body:
                payload = json.loads(response.body)
                if isinstance(payload, dict) and isinstance(payload.get("code"), str):
                    resolved_code = payload["code"]
            if resolved_code is None:
                resolved_code = ERRORS.get(status, DEFAULT_ERROR)[0]

        if outcome is not None:
            resolved_outcome = outcome
        elif status is not None and 200 <= status < 300:
            resolved_outcome = "success"
        elif status == 409:
            resolved_outcome = "conflict"
        else:
            resolved_outcome = "error"

        event = {
            "timestamp": datetime.now(timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "method": method,
            "route": route,
            "status": status,
            "code": resolved_code,
            "latency_ms": round(max(0.0, (monotonic() - started) * 1000), 2),
            "request_id": request_id,
            "outcome": resolved_outcome,
        }
        ACCESS_LOGGER.info("%s", json.dumps(event, separators=(",", ":"), ensure_ascii=False))
    except Exception:
        return


def read_proof(request: Request, model: type[ProofType]) -> tuple[Challenge, bytes, ProofType]:
    fields = {}
    for name in model.model_fields:
        header = "x-elion-" + name.replace("_", "-")
        values = request.headers.getlist(header)
        if len(values) != 1:
            raise ValueError
        fields[name] = values[0]
    proof = model.model_validate(fields)
    challenge = Challenge(UUID(proof.device_id), bytes.fromhex(proof.challenge))
    return challenge, bytes.fromhex(proof.signature), proof


def track_work(endpoint):
    """A thread só inicia se a reserva ainda estiver válida."""
    @wraps(endpoint)
    def run(request: Request):
        work = request.state.work
        if not work.set_running_or_notify_cancel():
            return error(503)
        status = 500
        try:
            result = endpoint(request)
            status = result.status_code if isinstance(result, JSONResponse) else 200
            return result
        finally:
            work.set_result(status)

    return run


def install_auth_routes(app: FastAPI, registry: PairingRegistry | None) -> None:
    limits = {"/auth/challenge": 60, "/auth/pair": 5, "/auth/check": 5}
    pending = dict.fromkeys(limits, 0)
    history = {path: deque() for path in limits}

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return error(422)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return error(exc.status_code)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        started = monotonic()
        path = request.scope["path"]
        method = request.method

        def emit(response=None, *, status=None, outcome=None):
            log_request_event(
                method=method,
                path=path,
                status=response.status_code if response is not None else status,
                started=started,
                request_id=getattr(request.state, "log_request_id", None),
                outcome=outcome if outcome is not None else getattr(request.state, "log_outcome", None),
                response=response,
            )

        if not (path.startswith("/auth/") or path == "/chat"):
            try:
                response = await call_next(request)
            except asyncio.CancelledError:
                emit(status=None, outcome="error")
                raise
            except Exception:
                # Rotas fora de /auth e /chat também não ecoam exceções internas.
                response = error(500)
            emit(response)
            return response

        release = None
        if path.startswith("/auth/"):
            if path not in limits:
                response = error(404)
                emit(response)
                return response

            # A reserva é feita no loop do servidor, antes do primeiro await.
            window = history[path]
            now = monotonic()
            while window and window[0] <= now - 60:
                window.popleft()
            if pending[path] + len(window) >= limits[path]:
                response = error(429)
                emit(response)
                return response

            def release(status):
                pending[path] -= 1
                if path == "/auth/challenge" or status >= 400:
                    window.append(monotonic())

            pending[path] += 1
        work = request.state.work = Future()
        try:
            response = await dispatch(request, call_next, path)
        except asyncio.CancelledError:
            # cancel() é atômico com o início da thread. Se ela já iniciou,
            # devolva a vaga no loop somente quando o trabalho terminar.
            if work.cancel():
                if release is not None:
                    pending[path] -= 1
            elif release is not None:
                loop = asyncio.get_running_loop()
                work.add_done_callback(
                    lambda done: loop.call_soon_threadsafe(release, done.result())
                )
            emit(status=None, outcome="error")
            raise
        except (OSError, sqlite3.Error):
            response = error(503)
        except Exception:
            # Não propagar ao servidor exceções que possam conter a entrada.
            response = error(500)

        if release is not None:
            release(response.status_code)
        response.headers["Cache-Control"] = "no-store"
        emit(response)
        return response

    async def dispatch(request, call_next, path):
        if request.method != "POST":
            return error(405)
        if request.scope.get("raw_path", path.encode()) != path.encode() or request.scope["query_string"]:
            return error(400)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_BODY:
                return error(413)
            body.extend(chunk)
        request.state.body = bytes(body)
        if registry is None:
            return error(503)

        return await call_next(request)

    @app.post("/auth/challenge")
    @track_work
    def challenge(request: Request):
        try:
            data = challenge_input.validate_json(request.state.body)
            public_key = bytes.fromhex(data.public_key) if isinstance(data, PairChallenge) else None
        except ValueError:
            return error(400)
        if public_key is not None:
            issued = registry.challenge(public_key)
        else:
            if not any(
                device.device_id == data.device_id and device.revoked_at is None
                for device in registry.list_devices()
            ):
                return error(401)
            issued = registry.storage.authentication_challenge(data.device_id)
        if issued is None:
            return error(401)
        return {
            "device_id": str(issued.device_id),
            "challenge": issued.nonce.hex(),
            "expires_in": 60,
        }

    @app.post("/auth/pair", status_code=201)
    @track_work
    def pair(request: Request):
        body = request.state.body
        try:
            code = body.decode("utf-8")
        except UnicodeDecodeError:
            return error(400)
        if not code.isprintable() or len(code) > 19 or code.lstrip().startswith(("{", "[")):
            return error(400)
        try:
            challenge, signature, proof = read_proof(request, PairProof)
            key = bytes.fromhex(proof.public_key)
        except ValueError:
            return error(400)
        # A.3.2 usa uma rota fixa. Confira também a requisição HTTP efetiva.
        message = signed_message(challenge, "pair", request.method, request.scope["path"], body)
        if not verify(key, message, signature):
            return error(401)
        device = registry.pair(code, key, challenge, signature)
        if device is None:
            return error(401)
        return {"paired": True, "device_id": str(device.device_id)}

    @app.post("/auth/check")
    @track_work
    def check(request: Request):
        body = request.state.body
        try:
            if body:
                CheckBody.model_validate_json(body)
            challenge, signature, _ = read_proof(request, Proof)
        except ValueError:
            return error(400)
        identity = authenticate(
            registry.storage, challenge, signature,
            method=request.method, path=request.scope["path"], body=body,
        )
        if identity is None or identity.owner_id != registry.owner_id:
            return error(401)
        return {"authenticated": True}
