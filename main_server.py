"""Inicie com PYTHONPATH=src python main_server.py."""

import uvicorn

from elion.interfaces.api.app import create_app
from elion.runtime import shared_runtime


def main() -> None:
    with shared_runtime("mock") as assistant:
        uvicorn.run(create_app(assistant), host="127.0.0.1", port=8000, workers=1)


if __name__ == "__main__":
    main()
