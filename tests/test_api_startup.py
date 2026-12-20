from unittest.mock import patch

import pytest

import main_server
from elion.runtime import shared_runtime


@pytest.fixture(autouse=True)
def local_runtime(monkeypatch):
    monkeypatch.setenv("ELION_DATABASE_PATH", ":memory:")
    monkeypatch.delenv("ELION_MEMORY_DATABASE_URL", raising=False)


def test_servidor_local_compartilha_runtime_e_fecha_ao_sair():
    with (
        patch.object(main_server, "shared_runtime", wraps=shared_runtime) as runtime,
        patch.object(main_server.uvicorn, "run") as run,
    ):
        def serve(app, **options):
            assert options == {"host": "127.0.0.1", "port": 8000, "workers": 1}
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
