import asyncio
from unittest.mock import Mock

from httpx import ASGITransport, AsyncClient

from elion.core.assistant import ElionAssistant
from elion.interfaces.api.app import create_app


def test_cinco_rotas_e_health_independente():
    assistant = Mock(spec=ElionAssistant)
    app = create_app(assistant)
    assert app.state.assistant is assistant
    assert [(route.path, route.methods) for route in app.routes] == [
        ("/health", {"GET"}),
        ("/auth/challenge", {"POST"}),
        ("/auth/pair", {"POST"}),
        ("/auth/check", {"POST"}),
        ("/chat", {"POST"}),
    ]

    async def check_health():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/health")
            assert response.status_code == 200
            assert response.json() == {"status": "ok"}
            for path in ("/docs", "/redoc", "/openapi.json"):
                response = await client.get(path)
                assert response.status_code == 404
                assert response.headers["cache-control"] == "no-store"
                assert response.json() == {"code": "not_found", "detail": "Rota inexistente."}
            response = await client.get("/chat")
            assert response.status_code == 405
            assert response.headers["cache-control"] == "no-store"
            assert response.json() == {"code": "method_not_allowed", "detail": "Método inválido."}
            response = await client.post("/chat")
            assert response.status_code == 503
            assert response.headers["cache-control"] == "no-store"
            assert response.json() == {"code": "service_unavailable", "detail": "Serviço indisponível."}
            response = await client.post("/auth/check")
            assert response.status_code == 503
            assert response.headers["cache-control"] == "no-store"
            assert response.json() == {"code": "service_unavailable", "detail": "Serviço indisponível."}

    asyncio.run(check_health())
    assert assistant.mock_calls == []
