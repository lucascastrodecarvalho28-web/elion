"""Inicie com PYTHONPATH=src python main_server.py."""

import os
import sqlite3
from uuid import UUID

import uvicorn

from elion.core.security.logging import install_secret_redaction
from elion.interfaces.api.app import create_app
from elion.interfaces.api.auth_storage import AuthStorage
from elion.interfaces.api.pairing import PairingRegistry
from elion.runtime import shared_runtime


def local_registry() -> PairingRegistry | None:
    try:
        owner = UUID(os.getenv("ELION_PAIRING_OWNER_ID", ""))
        if owner.int:
            return PairingRegistry(AuthStorage(), owner)
    except (ValueError, OSError, sqlite3.Error):
        # A autenticação falha fechada e o health continua disponível.
        return None
    return None


def main() -> None:
    install_secret_redaction()
    with shared_runtime("mock") as assistant:
        app = create_app(assistant, local_registry())
        uvicorn.run(app, host="127.0.0.1", port=8000, workers=1, access_log=False)


if __name__ == "__main__":
    main()
