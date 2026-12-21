from fastapi import FastAPI

from elion.core.assistant import ElionAssistant
from elion.interfaces.api.auth_routes import install_auth_routes
from elion.interfaces.api.chat import install_chat_route
from elion.interfaces.api.pairing import PairingRegistry
from elion.interfaces.api.schemas import HealthResponse


def create_app(assistant: ElionAssistant, registry: PairingRegistry | None = None) -> FastAPI:
    """O processo que fornece o assistente é responsável por encerrá-lo."""
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)
    app.state.assistant = assistant

    @app.get("/health")
    async def health() -> HealthResponse:
        return HealthResponse()

    install_auth_routes(app, registry)
    install_chat_route(app, registry)
    return app
