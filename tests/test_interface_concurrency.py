"""Validação determinística de concorrência entre Telegram e API no mesmo processo."""

import asyncio
from contextlib import contextmanager
from threading import Barrier, Event, Lock
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from elion.core.assistant import ElionAssistant
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.models import ConversationMessage
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
from elion.core.errors import ProviderConnectionError
from elion.core.providers.base import BaseAIProvider
from elion.interfaces.api.app import create_app
from elion.interfaces.api.auth_storage import AuthStorage
from elion.interfaces.api.pairing import PairingRegistry
from elion.interfaces.server_lifecycle import AdmissionMiddleware, WorkTracker
from elion.interfaces.telegram import TelegramInterface
from test_api_auth import generate_key
from test_api_auth_routes import enroll, proof
from test_api_chat import body, post_chat


TIMEOUT = 5


@pytest.fixture
def anyio_backend():
    return "asyncio"


def make_update(telegram_user_id: int, text: str):
    update = Mock()
    update.effective_chat.type = "private"
    update.effective_user.id = telegram_user_id
    update.effective_message.text = text
    update.effective_message.reply_text = AsyncMock()
    return update


def assert_complete_pairs(history, expected_pairs):
    assert len(history) == len(expected_pairs) * 2
    for index, (user_text, assistant_text) in enumerate(expected_pairs):
        user_msg = history[index * 2]
        assistant_msg = history[index * 2 + 1]
        assert user_msg.role == "user"
        assert user_msg.content == user_text
        assert assistant_msg.role == "assistant"
        assert assistant_msg.content == assistant_text


class CoordinatedProvider(BaseAIProvider):
    provider_name = "coordinated"
    model_name = "coordinated-model"

    def __init__(self, handler):
        self._handler = handler
        self._lock = Lock()
        self.in_flight = 0
        self.max_in_flight = 0
        self.order = []
        self.snapshots = []

    def generate_response(self, message: str) -> str:
        raise AssertionError("Esperada chamada via generate_conversation.")

    def generate_conversation(self, messages) -> str:
        snapshot = [(item["role"], item["content"]) for item in messages]
        last_message = snapshot[-1][1]
        with self._lock:
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
            self.order.append(last_message)
            self.snapshots.append(snapshot)
        try:
            return self._handler(last_message, snapshot)
        finally:
            with self._lock:
                self.in_flight -= 1


def track_second_hold_turn(monkeypatch, session_manager, second_waiting):
    original_hold_turn = session_manager.hold_turn
    hold_calls = 0
    hold_lock = Lock()

    @contextmanager
    def tracked_hold_turn(user_id, session_id):
        nonlocal hold_calls
        with hold_lock:
            hold_calls += 1
            call_number = hold_calls
        if call_number == 2:
            second_waiting.set()
        with original_hold_turn(user_id, session_id):
            yield

    monkeypatch.setattr(session_manager, "hold_turn", tracked_hold_turn)


def build_joint_env(tmp_path, provider, owner_id, telegram_map):
    manager = SessionManager(
        storage=SQLiteConversationStorage(tmp_path / "conversations.db")
    )
    assistant = ElionAssistant(provider=provider, session_manager=manager)
    registry = PairingRegistry(AuthStorage(tmp_path / "auth.db"), owner_id)
    tracker = WorkTracker()
    tracker.accepting = True
    app = create_app(assistant, registry)
    app.add_middleware(AdmissionMiddleware, tracker=tracker)
    telegram = TelegramInterface(
        assistant,
        frozenset(telegram_map.keys()),
        identity_resolver=lambda raw_id: telegram_map.get(int(raw_id)),
        run_work=tracker.run,
    )
    return assistant, registry, tracker, app, telegram


@pytest.mark.anyio
@pytest.mark.parametrize("first_interface", ["telegram", "api"])
async def test_mesma_sessao_serializa_nas_duas_direcoes(
    tmp_path, monkeypatch, first_interface
):
    owner_id = uuid4()
    telegram_id = 1001
    first_msg = f"primeira-{first_interface}"
    second_msg = "segunda-api" if first_interface == "telegram" else "segunda-telegram"

    first_entered = Event()
    second_entered = Event()
    second_waiting = Event()
    release_first = Event()

    def handle(message, _snapshot):
        if message == first_msg:
            first_entered.set()
            assert release_first.wait(TIMEOUT), "Timeout liberando o primeiro turno."
        else:
            second_entered.set()
        return f"resp:{message}"

    provider = CoordinatedProvider(handle)
    assistant, registry, tracker, app, telegram = build_joint_env(
        tmp_path, provider, owner_id, {telegram_id: owner_id}
    )
    track_second_hold_turn(monkeypatch, assistant.session_manager, second_waiting)

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            first_raw = body(first_msg)
            second_raw = body(second_msg)
            first_headers = (
                await proof(client, key, first_raw, device, path="/chat")
                if first_interface == "api"
                else None
            )
            second_headers = (
                await proof(client, key, second_raw, device, path="/chat")
                if first_interface == "telegram"
                else None
            )

            update_first = make_update(telegram_id, first_msg)
            update_second = make_update(telegram_id, second_msg)

            if first_interface == "telegram":
                first_task = asyncio.create_task(
                    telegram.handle_message(update_first, None)
                )
            else:
                first_task = asyncio.create_task(
                    post_chat(client, first_headers, first_raw)
                )

            assert await asyncio.to_thread(first_entered.wait, TIMEOUT)

            if first_interface == "telegram":
                second_task = asyncio.create_task(
                    post_chat(client, second_headers, second_raw)
                )
            else:
                second_task = asyncio.create_task(
                    telegram.handle_message(update_second, None)
                )

            assert await asyncio.to_thread(second_waiting.wait, TIMEOUT)
            assert provider.max_in_flight == 1
            assert not second_entered.is_set()

            release_first.set()
            first_result, second_result = await asyncio.wait_for(
                asyncio.gather(first_task, second_task), TIMEOUT
            )
            await asyncio.wait_for(tracker.drain(), TIMEOUT)

            if first_interface == "telegram":
                update_first.effective_message.reply_text.assert_awaited_once_with(
                    f"resp:{first_msg}"
                )
                assert second_result.status_code == 200
                assert second_result.json() == {"response": f"resp:{second_msg}"}
            else:
                assert first_result.status_code == 200
                assert first_result.json() == {"response": f"resp:{first_msg}"}
                update_second.effective_message.reply_text.assert_awaited_once_with(
                    f"resp:{second_msg}"
                )

        assert provider.max_in_flight == 1
        assert provider.order == [first_msg, second_msg]
        assert provider.snapshots[1] == [
            ("user", first_msg),
            ("assistant", f"resp:{first_msg}"),
            ("user", second_msg),
        ]

        user_id = str(owner_id)
        session = assistant.session_manager.get_or_create_main_session(user_id)
        history = assistant.session_manager.get_history(user_id, session.session_id)
        assert_complete_pairs(
            history,
            [
                (first_msg, f"resp:{first_msg}"),
                (second_msg, f"resp:{second_msg}"),
            ],
        )
    finally:
        release_first.set()
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_sessoes_de_donos_diferentes_executam_em_paralelo(tmp_path):
    owner_api = uuid4()
    owner_tg = uuid4()
    telegram_id = 2002
    barrier = Barrier(2, timeout=TIMEOUT)

    def handle(message, _snapshot):
        barrier.wait(TIMEOUT)
        return f"resp:{message}"

    provider = CoordinatedProvider(handle)
    assistant, registry, tracker, app, telegram = build_joint_env(
        tmp_path, provider, owner_api, {telegram_id: owner_tg}
    )

    api_user = str(owner_api)
    tg_user = str(owner_tg)
    api_session = assistant.session_manager.get_or_create_main_session(api_user)
    tg_session = assistant.session_manager.get_or_create_main_session(tg_user)
    assistant.session_manager.add_messages(
        api_user,
        api_session.session_id,
        [
            ConversationMessage(role="user", content="hist-api"),
            ConversationMessage(role="assistant", content="resp-hist-api"),
        ],
    )
    assistant.session_manager.add_messages(
        tg_user,
        tg_session.session_id,
        [
            ConversationMessage(role="user", content="hist-tg"),
            ConversationMessage(role="assistant", content="resp-hist-tg"),
        ],
    )

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            raw = body("msg-api")
            headers = await proof(client, key, raw, device, path="/chat")
            update = make_update(telegram_id, "msg-tg")

            api_result, _ = await asyncio.wait_for(
                asyncio.gather(
                    post_chat(client, headers, raw),
                    telegram.handle_message(update, None),
                ),
                TIMEOUT,
            )
            await asyncio.wait_for(tracker.drain(), TIMEOUT)

            assert api_result.status_code == 200
            assert api_result.json() == {"response": "resp:msg-api"}
            update.effective_message.reply_text.assert_awaited_once_with("resp:msg-tg")

        assert provider.max_in_flight == 2
        snapshots_by_msg = {snap[-1][1]: snap for snap in provider.snapshots}
        assert snapshots_by_msg == {
            "msg-api": [
                ("user", "hist-api"),
                ("assistant", "resp-hist-api"),
                ("user", "msg-api"),
            ],
            "msg-tg": [
                ("user", "hist-tg"),
                ("assistant", "resp-hist-tg"),
                ("user", "msg-tg"),
            ],
        }

        assert api_session.session_id != tg_session.session_id
        assert_complete_pairs(
            assistant.session_manager.get_history(api_user, api_session.session_id),
            [("hist-api", "resp-hist-api"), ("msg-api", "resp:msg-api")],
        )
        assert_complete_pairs(
            assistant.session_manager.get_history(tg_user, tg_session.session_id),
            [("hist-tg", "resp-hist-tg"), ("msg-tg", "resp:msg-tg")],
        )
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_cancelamento_no_meio_no_telegram_preserva_par_completo(
    tmp_path, monkeypatch
):
    owner_id = uuid4()
    telegram_id = 3003
    entered = Event()
    second_waiting = Event()
    second_entered = Event()
    release = Event()

    def handle(message, _snapshot):
        if message == "turno-tg":
            entered.set()
            assert release.wait(TIMEOUT), "Timeout liberando turno cancelado."
        else:
            second_entered.set()
        return f"resp:{message}"

    provider = CoordinatedProvider(handle)
    assistant, registry, tracker, app, telegram = build_joint_env(
        tmp_path, provider, owner_id, {telegram_id: owner_id}
    )
    track_second_hold_turn(monkeypatch, assistant.session_manager, second_waiting)

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            raw = body("turno-api")
            headers = await proof(client, key, raw, device, path="/chat")

            update = make_update(telegram_id, "turno-tg")
            tg_task = asyncio.create_task(telegram.handle_message(update, None))
            assert await asyncio.to_thread(entered.wait, TIMEOUT)

            tg_task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(tg_task, TIMEOUT)

            assert any(not work.done() for work in tracker.pending)
            api_task = asyncio.create_task(post_chat(client, headers, raw))
            assert await asyncio.to_thread(second_waiting.wait, TIMEOUT)
            assert provider.max_in_flight == 1
            assert not second_entered.is_set()

            release.set()
            api_result = await asyncio.wait_for(api_task, TIMEOUT)
            await asyncio.wait_for(tracker.drain(), TIMEOUT)
            assert not tracker.pending

            assert api_result.status_code == 200
            assert api_result.json() == {"response": "resp:turno-api"}

        assert provider.max_in_flight == 1
        assert provider.order == ["turno-tg", "turno-api"]
        assert provider.snapshots[1] == [
            ("user", "turno-tg"),
            ("assistant", "resp:turno-tg"),
            ("user", "turno-api"),
        ]
        user_id = str(owner_id)
        session = assistant.session_manager.get_or_create_main_session(user_id)
        history = assistant.session_manager.get_history(user_id, session.session_id)
        assert_complete_pairs(
            history,
            [("turno-tg", "resp:turno-tg"), ("turno-api", "resp:turno-api")],
        )
    finally:
        release.set()
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_cancelamento_no_meio_na_api_preserva_par_completo(
    tmp_path, monkeypatch
):
    owner_id = uuid4()
    telegram_id = 4004
    entered = Event()
    second_waiting = Event()
    second_entered = Event()
    release = Event()

    def handle(message, _snapshot):
        if message == "turno-api":
            entered.set()
            assert release.wait(TIMEOUT), "Timeout liberando turno cancelado da API."
        else:
            second_entered.set()
        return f"resp:{message}"

    provider = CoordinatedProvider(handle)
    assistant, registry, tracker, app, telegram = build_joint_env(
        tmp_path, provider, owner_id, {telegram_id: owner_id}
    )
    track_second_hold_turn(monkeypatch, assistant.session_manager, second_waiting)

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            raw = body("turno-api")
            headers = await proof(client, key, raw, device, path="/chat")

            api_task = asyncio.create_task(post_chat(client, headers, raw))
            assert await asyncio.to_thread(entered.wait, TIMEOUT)

            api_task.cancel()
            assert any(not work.done() for work in tracker.pending)

            update = make_update(telegram_id, "turno-tg")
            tg_task = asyncio.create_task(telegram.handle_message(update, None))
            assert await asyncio.to_thread(second_waiting.wait, TIMEOUT)
            assert provider.max_in_flight == 1
            assert not second_entered.is_set()

            # BaseHTTPMiddleware aguarda a thread em execução antes de concluir o cancelamento.
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(api_task, TIMEOUT)
            await asyncio.wait_for(tg_task, TIMEOUT)

            await asyncio.wait_for(tracker.drain(), TIMEOUT)
            assert not tracker.pending

            update.effective_message.reply_text.assert_awaited_once_with("resp:turno-tg")

        assert provider.max_in_flight == 1
        assert provider.order == ["turno-api", "turno-tg"]
        assert provider.snapshots[1] == [
            ("user", "turno-api"),
            ("assistant", "resp:turno-api"),
            ("user", "turno-tg"),
        ]
        user_id = str(owner_id)
        session = assistant.session_manager.get_or_create_main_session(user_id)
        history = assistant.session_manager.get_history(user_id, session.session_id)
        assert_complete_pairs(
            history,
            [("turno-api", "resp:turno-api"), ("turno-tg", "resp:turno-tg")],
        )
    finally:
        release.set()
        assistant.session_manager.close()


@pytest.mark.anyio
@pytest.mark.parametrize("failing_interface", ["api", "telegram"])
async def test_falha_de_provedor_numa_interface_nao_afeta_a_outra(
    tmp_path, monkeypatch, failing_interface
):
    owner_id = uuid4()
    telegram_id = 5005
    fail_msg = f"falha-{failing_interface}"
    ok_msg = "ok-telegram" if failing_interface == "api" else "ok-api"
    entered_failure = Event()
    second_waiting = Event()
    ok_entered = Event()
    release_failure = Event()

    def handle(message, _snapshot):
        if message == fail_msg:
            entered_failure.set()
            assert release_failure.wait(TIMEOUT), "Timeout liberando falha simulada."
            raise ProviderConnectionError("marcador-ficticio-A44")
        ok_entered.set()
        return f"resp:{message}"

    provider = CoordinatedProvider(handle)
    assistant, registry, tracker, app, telegram = build_joint_env(
        tmp_path, provider, owner_id, {telegram_id: owner_id}
    )
    track_second_hold_turn(monkeypatch, assistant.session_manager, second_waiting)

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            fail_raw = body(fail_msg)
            ok_raw = body(ok_msg)
            fail_headers = (
                await proof(client, key, fail_raw, device, path="/chat")
                if failing_interface == "api"
                else None
            )
            ok_headers = (
                await proof(client, key, ok_raw, device, path="/chat")
                if failing_interface == "telegram"
                else None
            )

            fail_update = make_update(telegram_id, fail_msg)
            ok_update = make_update(telegram_id, ok_msg)

            if failing_interface == "api":
                fail_task = asyncio.create_task(
                    post_chat(client, fail_headers, fail_raw)
                )
            else:
                fail_task = asyncio.create_task(
                    telegram.handle_message(fail_update, None)
                )

            assert await asyncio.to_thread(entered_failure.wait, TIMEOUT)

            if failing_interface == "api":
                ok_task = asyncio.create_task(
                    telegram.handle_message(ok_update, None)
                )
            else:
                ok_task = asyncio.create_task(
                    post_chat(client, ok_headers, ok_raw)
                )

            assert await asyncio.to_thread(second_waiting.wait, TIMEOUT)
            assert provider.max_in_flight == 1
            assert not ok_entered.is_set()

            release_failure.set()
            fail_result, ok_result = await asyncio.wait_for(
                asyncio.gather(fail_task, ok_task), TIMEOUT
            )
            await asyncio.wait_for(tracker.drain(), TIMEOUT)

            if failing_interface == "api":
                assert fail_result.status_code == 502
                assert fail_result.json() == {
                    "code": "provider_unavailable",
                    "detail": "Não foi possível obter resposta do provedor de IA.",
                }
                assert "marcador-ficticio-A44" not in fail_result.text
                ok_update.effective_message.reply_text.assert_awaited_once_with(
                    f"resp:{ok_msg}"
                )
            else:
                fail_update.effective_message.reply_text.assert_awaited_once_with(
                    "Não foi possível conectar ao provedor de IA."
                )
                assert ok_result.status_code == 200
                assert ok_result.json() == {"response": f"resp:{ok_msg}"}

        assert provider.max_in_flight == 1
        assert provider.order == [fail_msg, ok_msg]
        assert provider.snapshots[1] == [("user", ok_msg)]
        user_id = str(owner_id)
        session = assistant.session_manager.get_or_create_main_session(user_id)
        history = assistant.session_manager.get_history(user_id, session.session_id)
        assert_complete_pairs(history, [(ok_msg, f"resp:{ok_msg}")])
    finally:
        release_failure.set()
        assistant.session_manager.close()
