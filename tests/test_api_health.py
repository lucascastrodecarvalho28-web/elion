import asyncio
from unittest.mock import Mock

from httpx import ASGITransport, AsyncClient

from elion.core.assistant import ElionAssistant
from elion.interfaces.api.app import create_app


def test_health_e_unica_rota_e_nao_chama_assistente():
    assistant = Mock(spec=ElionAssistant)
    app = create_app(assistant)
    assert app.state.assistant is assistant
    assert [(route.path, route.methods) for route in app.routes] == [
        ("/health", {"GET"})
    ]

    async def check_health():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/health")
            assert response.status_code == 200
            assert response.json() == {"status": "ok"}

    asyncio.run(check_health())
    assert assistant.mock_calls == []
