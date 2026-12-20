import logging
import re
import traceback
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest

from test_api_auth import pair_device

import main_pairing
from elion.interfaces.api.auth_storage import AuthStorage
from elion.interfaces.api.pairing import PairingRegistry


@pytest.fixture
def clock():
    return Mock(return_value=1000.0)


@pytest.fixture
def registry(tmp_path, clock):
    return PairingRegistry(AuthStorage(tmp_path / "auth.db", clock=clock), uuid4())


def test_codigo_valido_uma_vez_e_identidade_do_servidor(registry, clock, caplog):
    code = registry.issue()
    assert re.fullmatch(r"[A-Z2-7]{4}(-[A-Z2-7]{4}){3}", code)
    clock.return_value += 299.99
    device = pair_device(registry, code)
    assert device.owner_id == registry.owner_id
    assert device.revoked_at is None
    assert pair_device(registry, code) is None
    assert registry.list_devices() == [device]
    assert code not in caplog.text
    assert code not in repr(device)


@pytest.mark.parametrize("elapsed", [300, 301])
def test_codigo_expirado_inclusive_no_limite(registry, clock, elapsed):
    code = registry.issue()
    clock.return_value += elapsed
    assert pair_device(registry, code) is None
    assert registry.list_devices() == []


def test_nova_emissao_invalida_apenas_codigo_do_proprietario(registry):
    other = PairingRegistry(registry.storage, uuid4())
    old = registry.issue()
    independent = other.issue()
    current = registry.issue()
    assert pair_device(registry, old) is None
    assert pair_device(registry, independent) is None
    assert pair_device(other, independent).owner_id == other.owner_id
    assert pair_device(registry, current.replace("-", "")).owner_id == registry.owner_id


def test_quatro_erros_ainda_permitem_acerto(registry):
    code = registry.issue()
    for _ in range(4):
        assert pair_device(registry, "inválido") is None
    assert pair_device(registry, code) is not None


def test_cinco_erros_bloqueiam_ate_nova_emissao(registry):
    code = registry.issue()
    wrong = ("B" if code[0] == "A" else "A") + code[1:]
    for _ in range(5):
        assert pair_device(registry, wrong) is None
    assert pair_device(registry, code) is None
    assert registry.list_devices() == []
    assert pair_device(registry, registry.issue()) is not None


@pytest.mark.parametrize("owner", [None, "", "inválido", str(UUID(int=0))])
def test_cli_recusa_sem_vinculo(tmp_path, monkeypatch, owner):
    monkeypatch.chdir(tmp_path)
    if owner is None:
        monkeypatch.delenv("ELION_PAIRING_OWNER_ID", raising=False)
    else:
        monkeypatch.setenv("ELION_PAIRING_OWNER_ID", owner)
    with pytest.raises(SystemExit) as error:
        main_pairing.main(["list"])
    assert error.value.code == 2
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize("command, compact", [("revoke", False), (None, False), ("revoke", True)])
def test_cli_erro_sem_codigo_na_cadeia(registry, command, compact, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    code = registry.issue()
    raw = code.replace("-", "")
    argument = raw if compact else code
    argv = [command, argument] if command else [argument]
    with pytest.raises(SystemExit) as error:
        main_pairing.main(argv)

    exc = error.value
    assert exc.code == 2
    assert exc.__context__ is None
    assert exc.__cause__ is None
    output = capsys.readouterr()
    assert output.out == ""
    assert "Argumentos inválidos. Consulte --help." in output.err
    for text in (output.err, caplog.text, repr(exc), "".join(traceback.format_exception(exc))):
        assert code not in text
        assert raw not in text
    assert pair_device(registry, code) is not None


def test_cli_emite_apenas_no_terminal_lista_e_revoga(tmp_path, monkeypatch, capsys, caplog):
    monkeypatch.chdir(tmp_path)
    owner = uuid4()
    monkeypatch.setenv("ELION_PAIRING_OWNER_ID", str(owner))
    monkeypatch.setattr(main_pairing.sys.stdout, "isatty", lambda: False)
    with pytest.raises(SystemExit):
        main_pairing.main(["issue"])
    assert not (tmp_path / "data").exists()
    capsys.readouterr()

    monkeypatch.setattr(main_pairing.sys.stdout, "isatty", lambda: True)
    assert main_pairing.main(["issue"]) == 0
    output = capsys.readouterr()
    code = output.out.strip()
    assert output.err == ""
    with pytest.raises(SystemExit):
        main_pairing.main(["revoke", code])
    registry = PairingRegistry(AuthStorage(), owner)
    device = pair_device(registry, code)
    assert main_pairing.main(["list"]) == 0
    assert main_pairing.main(["revoke", str(device.device_id)]) == 0
    assert main_pairing.main(["list"]) == 0
    output = capsys.readouterr()
    assert output.out.splitlines() == [
        f"{device.device_id} ativo",
        f"{device.device_id} revogado",
    ]
    assert code not in output.err + caplog.text
