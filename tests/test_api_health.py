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
                assert (await client.get(path)).status_code == 404
            assert (await client.get("/chat")).status_code == 405
            assert (await client.post("/chat")).status_code == 503
            assert (await client.post("/auth/check")).status_code == 503

    asyncio.run(check_health())
    assert assistant.mock_calls == []
