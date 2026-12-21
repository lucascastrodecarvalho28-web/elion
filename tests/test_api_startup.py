import sqlite3
from unittest.mock import patch
from uuid import uuid4

import pytest

import main_server
from elion.runtime import shared_runtime


@pytest.fixture(autouse=True)
def local_runtime(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ELION_PAIRING_OWNER_ID", str(uuid4()))
    monkeypatch.setenv("ELION_DATABASE_PATH", ":memory:")
    monkeypatch.delenv("ELION_MEMORY_DATABASE_URL", raising=False)


def test_servidor_local_compartilha_runtime_e_fecha_ao_sair():
    with (
        patch.object(main_server, "shared_runtime", wraps=shared_runtime) as runtime,
        patch.object(main_server.uvicorn, "run") as run,
    ):
        def serve(app, **options):
            assert options == {"host": "127.0.0.1", "port": 8000, "workers": 1, "access_log": False}
            assert not app.state.assistant.session_manager.storage._closed

        run.side_effect = serve
        main_server.main()

    runtime.assert_called_once_with("mock")
    run.assert_called_once()
    app = run.call_args.args[0]
    assert app.state.assistant.session_manager.storage._closed


def test_falha_no_servidor_fecha_runtime_e_propaga_erro():
    with patch.object(main_server.uvicorn, "run", side_effect=RuntimeError("falha")) as run:
        with pytest.raises(RuntimeError, match="falha"):
            main_server.main()

    app = run.call_args.args[0]
    assert app.state.assistant.session_manager.storage._closed


@pytest.mark.parametrize("fail", [False, True])
def test_conexoes_de_autenticacao_fechadas_inclusive_em_falha(monkeypatch, fail):
    connections = []
    connect = sqlite3.connect

    def track(path, *args, **kwargs):
        db = connect(path, *args, **kwargs)
        if str(path).endswith("elion_auth.db"):
            connections.append(db)
        return db

    monkeypatch.setattr(sqlite3, "connect", track)
    with (
        patch.object(main_server, "install_secret_redaction") as protect,
        patch.object(main_server.uvicorn, "run") as run,
    ):
        if fail:
            run.side_effect = RuntimeError("falha")
            with pytest.raises(RuntimeError, match="falha"):
                main_server.main()
        else:
            main_server.main()
    protect.assert_called_once_with()
    assert connections
    for db in connections:
        with pytest.raises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")


@pytest.mark.parametrize("fail", [False, True])
def test_montagem_conjunta_usa_um_runtime_e_fecha_uma_vez(fail):
    from elion.core.conversation.sqlite_storage import SQLiteConversationStorage

    storage = SQLiteConversationStorage(":memory:")
    with (
        patch.object(main_server, "telegram_settings", return_value=("ficticio", {123})),
        patch.object(main_server, "shared_runtime", wraps=shared_runtime) as runtime,
        patch("elion.runtime.SQLiteConversationStorage", return_value=storage) as create_storage,
        patch.object(storage, "close", wraps=storage.close) as close,
        patch.object(main_server, "create_telegram_application") as telegram,
        patch.object(main_server.uvicorn, "Config") as config,
        patch.object(main_server.JointServer, "run_joint") as run,
    ):
        if fail:
            run.side_effect = RuntimeError("falha")
            with pytest.raises(RuntimeError, match="falha"):
                main_server.main(joint=True)
        else:
            main_server.main(joint=True)
    runtime.assert_called_once_with("mock")
    create_storage.assert_called_once_with(":memory:")
    run.assert_awaited_once()
    api = config.call_args.args[0]
    config.assert_called_once_with(api, host="127.0.0.1", port=8000, workers=1, access_log=False)
    assert telegram.call_args.args[0] is api.state.assistant
    assert api.state.assistant.session_manager.storage is storage
    close.assert_called_once_with()
    assert storage._closed


@pytest.mark.parametrize("component", ["create_app", "create_telegram_application"])
def test_falha_na_montagem_conjunta_fecha_runtime(component):
    with (
        patch.object(main_server, "telegram_settings", return_value=("ficticio", {123})),
        patch.object(main_server, component, side_effect=RuntimeError("montagem")) as factory,
        patch.object(main_server.JointServer, "run_joint") as run,
        pytest.raises(RuntimeError, match="montagem"),
    ):
        main_server.main(joint=True)
    assert factory.call_args.args[0].session_manager.storage._closed
    run.assert_not_called()
