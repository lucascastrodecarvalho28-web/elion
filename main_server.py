"""Inicie com PYTHONPATH=src python main_server.py e acrescente --joint para incluir Telegram."""

import argparse
import asyncio
import logging
import os
import sqlite3
from uuid import UUID

import uvicorn

from elion.core.security.logging import install_secret_redaction
from elion.interfaces.api.app import create_app
from elion.interfaces.api.auth_storage import AuthStorage
from elion.interfaces.api.pairing import PairingRegistry
from elion.interfaces.server_lifecycle import (
    AdmissionMiddleware, JointFailure, JointServer, WorkTracker,
)
from elion.interfaces.telegram import create_telegram_application
from elion.runtime import shared_runtime
from main_telegram import telegram_settings


def local_registry() -> PairingRegistry | None:
    try:
        owner = UUID(os.getenv("ELION_PAIRING_OWNER_ID", ""))
        if owner.int:
            return PairingRegistry(AuthStorage(), owner)
    except (ValueError, OSError, sqlite3.Error):
        # A autenticação falha fechada e o health continua disponível.
        return None
    return None


def main(*, joint: bool = False) -> None:
    install_secret_redaction()
    try:
        return _serve(joint)
    except JointFailure:
        raise
    except Exception as exc:
        if not joint:
            raise
        failure = JointFailure("montagem ou fechamento do runtime", type(exc).__name__)
    raise failure


def _serve(joint: bool) -> None:
    options = dict(host="127.0.0.1", port=8000, workers=1, access_log=False)
    with shared_runtime("mock") as assistant:
        app = create_app(assistant, local_registry())
        if not joint:
            uvicorn.run(app, **options)
            return

        token, allowed_users = telegram_settings()
        tracker = WorkTracker()
        app.add_middleware(AdmissionMiddleware, tracker=tracker)
        telegram = create_telegram_application(
            assistant, token, allowed_users, run_work=tracker.run
        )
        config = uvicorn.Config(app, **options)
        asyncio.run(JointServer(config, telegram, tracker).run_joint())


def cli() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--joint", action="store_true", help="Iniciar Telegram e API juntos.")
    args = parser.parse_args()
    try:
        main(joint=args.joint)
    except JointFailure as exc:
        logging.error("%s", exc)
        return 1
    except Exception as exc:
        logging.error("Falha no servidor ELION (%s).", type(exc).__name__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(cli())
