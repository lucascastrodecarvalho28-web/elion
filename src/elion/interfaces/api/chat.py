"""Chat autenticado da ponte Android."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from elion.core.assistant import ElionAssistant
from elion.interfaces.api.auth import authenticate
from elion.interfaces.api.auth_routes import error, read_proof, track_work
from elion.interfaces.api.pairing import PairingRegistry
from elion.interfaces.api.schemas import ChatRequest, ChatResponse, Proof


def install_chat_route(app: FastAPI, registry: PairingRegistry | None) -> None:
    @app.post("/chat")
    @track_work
    def chat(request: Request):
        body = request.state.body
        data = ChatRequest.model_validate_json(body)
        message = data.message
        if not message.strip() or len(message) > ElionAssistant.MAX_MESSAGE_LENGTH:
            return error(400)
        if registry is None:
            return error(503)

        challenge, signature, _ = read_proof(request, Proof)
        identity = authenticate(
            registry.storage, challenge, signature,
            method=request.method, path=request.scope["path"], body=body,
        )
        if identity is None or identity.owner_id != registry.owner_id:
            return error(401)

        # Uma única chamada por requisição, sem reenvio automático.
        response = app.state.assistant.process_message(
            message,
            user_id=identity.user_id,
            owner_id=identity.owner_id,
        )
        if not isinstance(response, str):
            return error(500)
        return JSONResponse(
            ChatResponse(response=response).model_dump(),
            headers={"Cache-Control": "no-store"},
        )
