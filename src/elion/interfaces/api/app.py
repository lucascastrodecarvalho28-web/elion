from fastapi import FastAPI

from elion.core.assistant import ElionAssistant
from elion.interfaces.api.schemas import HealthResponse


def create_app(assistant: ElionAssistant) -> FastAPI:
    """O processo que fornece o assistente é responsável por encerrá-lo."""
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.state.assistant = assistant

    @app.get("/health")
    async def health() -> HealthResponse:
        return HealthResponse()

    return app
