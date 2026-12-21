import asyncio
from concurrent.futures import Future
from threading import Event
from unittest.mock import AsyncMock, Mock

import pytest
import uvicorn
from httpx import ASGITransport, AsyncClient

from elion.interfaces.api.app import create_app
from elion.interfaces.server_lifecycle import (
    AdmissionMiddleware, JointFailure, JointServer, WorkTracker,
)
from elion.interfaces.telegram import TelegramInterface, WorkRejected


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def setup(monkeypatch):
    events = []
    telegram = Mock(running=False)
    telegram.updater.running = False

    async def initialize():
        events.append("initialize")

    async def start():
        events.append("start")
        telegram.running = True

    async def bind(server, sockets=None):
        events.append("bind")
        server.started = True

    async def loop(server):
        events.append("serve")

    async def shutdown(server, sockets=None):
        events.append("http.stop")

    telegram.initialize = initialize
    telegram.start = start
    telegram.updater.start_polling = AsyncMock(side_effect=lambda: events.append("poll"))
    telegram.updater.stop = AsyncMock(side_effect=lambda: events.append("poll.stop"))
    telegram.stop = AsyncMock(side_effect=lambda: events.append("stop"))
    telegram.shutdown = AsyncMock(side_effect=lambda: events.append("shutdown"))
    monkeypatch.setattr(uvicorn.Server, "startup", bind)
    monkeypatch.setattr(uvicorn.Server, "main_loop", loop)
    monkeypatch.setattr(uvicorn.Server, "shutdown", shutdown)
    tracker = WorkTracker()
    api = create_app(Mock())
    api.add_middleware(AdmissionMiddleware, tracker=tracker)
    config = uvicorn.Config(api, log_config=None, lifespan="off")
    return JointServer(config, telegram, tracker), events


@pytest.mark.anyio
async def test_ciclo_completo_e_admissao(setup, monkeypatch):
    server, events = setup
    async with AsyncClient(
        transport=ASGITransport(app=server.config.app), base_url="http://test"
    ) as client:
        async def loop(self):
            assert (await client.get("/health")).status_code == 200
            events.append("serve")
            self.handle_exit(None, None)
            assert (await client.get("/health")).status_code == 503

        monkeypatch.setattr(uvicorn.Server, "main_loop", loop)
        assert (await client.get("/health")).status_code == 503
        await server.run_joint()
        assert (await client.get("/health")).status_code == 503
    assert events == [
        "initialize", "start", "bind", "poll", "serve",
        "poll.stop", "http.stop", "stop", "shutdown",
    ]


@pytest.mark.anyio
@pytest.mark.parametrize("stage, cleanup", [
    ("initialize", ["shutdown"]),
    ("start", ["shutdown"]),
    ("bind", ["stop", "shutdown"]),
    ("poll", ["http.stop", "stop", "shutdown"]),
    ("loop", ["poll.stop", "http.stop", "stop", "shutdown"]),
])
async def test_falha_parcial_preserva_origem(setup, stage, cleanup):
    server, events = setup
    app = server.application
    failure = RuntimeError("falha original")
    target, name = {
        "initialize": (app, "initialize"),
        "start": (app, "start"),
        "bind": (server, "startup"),
        "poll": (app.updater, "start_polling"),
        "loop": (server, "main_loop"),
    }[stage]
    if stage == "loop":
        target = uvicorn.Server
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(target, name, AsyncMock(side_effect=failure))
        with pytest.raises(RuntimeError) as caught:
            await server.run_joint()
    assert caught.value.classification == type(failure).__name__
    assert caught.value.__context__ is None
    assert [e for e in events if e.endswith("stop") or e == "shutdown"] == cleanup
    assert not server.tracker.accepting


@pytest.mark.anyio
async def test_falha_de_limpeza_nao_oculta_falha_inicial(setup, caplog):
    server, events = setup
    failure = OSError("inicial")
    server.application.updater.start_polling.side_effect = failure
    server.application.stop.side_effect = RuntimeError("detalhe-ficticio")
    with pytest.raises(JointFailure) as caught:
        await server.run_joint()
    assert caught.value.classification == type(failure).__name__
    assert caught.value.__context__ is None
    assert "detalhe-ficticio" not in caplog.text
    assert "processamento Telegram" in caplog.text
    assert events[-1] == "shutdown"


@pytest.mark.anyio
async def test_falha_no_encerramento_continua_limpeza(setup):
    server, events = setup
    server.application.updater.stop.side_effect = RuntimeError("falha")
    with pytest.raises(RuntimeError, match="encerrar"):
        await server.run_joint()
    assert events[-3:] == ["http.stop", "stop", "shutdown"]


@pytest.mark.anyio
@pytest.mark.parametrize("cancel_server", [False, True])
async def test_drenagem_de_thread_telegram_cancelada(setup, monkeypatch, cancel_server):
    server, events = setup
    started = asyncio.Event()
    stopping = asyncio.Event()
    release = Event()
    loop = asyncio.get_running_loop()

    def worker():
        loop.call_soon_threadsafe(started.set)
        assert release.wait(10)
        events.append("worker.done")

    async def serve(self):
        task = asyncio.create_task(self.tracker.run(worker))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    monkeypatch.setattr(uvicorn.Server, "main_loop", serve)
    async def drain():
        stopping.set()
        await WorkTracker.drain(server.tracker)

    monkeypatch.setattr(server.tracker, "drain", drain)
    task = asyncio.create_task(server.run_joint())
    try:
        await asyncio.wait_for(stopping.wait(), 5)
        assert not task.done()
        if cancel_server:
            task.cancel()
        with pytest.raises(WorkRejected):
            await server.tracker.run(lambda: "novo turno")
    finally:
        release.set()
        if cancel_server:
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, 5)
        else:
            await asyncio.wait_for(task, 5)
    assert events[-2:] == ["worker.done", "shutdown"]


@pytest.mark.anyio
async def test_telegram_sem_admissao_nao_responde_com_erro_de_cadastro():
    from elion.core.assistant import ElionAssistant

    assistant = Mock(spec=ElionAssistant)
    resolver = Mock()
    handler = TelegramInterface(assistant, frozenset({123}), resolver, WorkTracker().run)
    update = Mock()
    update.effective_chat.type = "private"
    update.effective_user.id = 123
    update.effective_message.text = "teste"
    update.effective_message.reply_text = AsyncMock()
    await handler.handle_message(update, None)
    resolver.assert_not_called()
    assistant.process_message.assert_not_called()
    update.effective_message.reply_text.assert_not_awaited()


@pytest.mark.anyio
async def test_drenagem_de_trabalho_http_cancelado():
    tracker = WorkTracker()
    tracker.accepting = True
    work = Future()
    started = asyncio.Event()

    async def app(scope, receive, send):
        scope["state"]["work"] = work
        assert work.set_running_or_notify_cancel()
        started.set()
        await asyncio.Event().wait()

    middleware = AdmissionMiddleware(app, tracker)
    task = asyncio.create_task(middleware({"type": "http", "state": {}}, None, None))
    await asyncio.wait_for(started.wait(), 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert any(not future.done() for future in tracker.pending)
    work.set_result(200)
    await asyncio.wait_for(tracker.drain(), 5)
    assert not tracker.pending


@pytest.mark.parametrize("entry", ["run_joint", "main", "main_close_failure"])
def test_telegram_real_401_fecha_transportes_sem_expor_detalhes(entry, monkeypatch, caplog):
    import traceback

    from telegram.ext import Application
    from telegram.request import BaseRequest

    import main_server
    from elion.runtime import SessionManager

    events = []
    marker = "ficticio-A41-apenas-teste"

    class Transport(BaseRequest):
        read_timeout = 1

        def __init__(self, name):
            self.name = name

        async def initialize(self):
            events.append(("open", self.name))

        async def shutdown(self):
            events.append(("close", self.name))

        async def do_request(self, url, method, **kwargs):
            assert url.endswith("/getMe")
            events.append(("getMe", self.name))
            return 401, b'{"ok":false,"error_code":401,"description":"Unauthorized"}'

    application = (
        Application.builder()
        .token("123:" + marker)
        .request(Transport("api"))
        .get_updates_request(Transport("updates"))
        .build()
    )
    monkeypatch.setenv("ELION_DATABASE_PATH", ":memory:")
    monkeypatch.delenv("ELION_MEMORY_DATABASE_URL", raising=False)
    monkeypatch.setattr(main_server, "local_registry", lambda: None)
    monkeypatch.setattr(main_server, "telegram_settings", lambda: ("fake", {123}))
    monkeypatch.setattr(main_server, "create_telegram_application", lambda *a, **kw: application)
    if entry == "main_close_failure":
        close = SessionManager.close

        def fail_close(manager):
            close(manager)
            raise OSError("secundario-" + marker)

        monkeypatch.setattr(SessionManager, "close", fail_close)

    with pytest.raises(JointFailure) as caught:
        if entry == "run_joint":
            config = uvicorn.Config(create_app(Mock()), log_config=None)
            asyncio.run(JointServer(config, application, WorkTracker()).run_joint())
        else:
            main_server.main(joint=True)

    assert sorted(events[:2]) == [("open", "api"), ("open", "updates")]
    assert events[2] == ("getMe", "api")
    assert sorted(events[3:]) == [("close", "api"), ("close", "updates")]
    error = caught.value
    assert error.stage == "Telegram.initialize"
    assert error.classification == "InvalidToken"
    assert error.__cause__ is error.__context__ is None
    assert marker not in repr(error) + str(error)
    assert marker not in "".join(traceback.format_exception(error))
    assert marker not in caplog.text
    if entry == "main_close_failure":
        assert "Falha secundária" in caplog.text
        assert "OSError" in caplog.text
