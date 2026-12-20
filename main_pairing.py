"""Administração local: PYTHONPATH=src python main_pairing.py issue|list|revoke."""

import argparse
import os
import sqlite3
import sys
from uuid import UUID

from elion.interfaces.api.auth_storage import AuthStorage
from elion.interfaces.api.pairing import PairingRegistry


class PairingParser(argparse.ArgumentParser):
    def error(self, message):
        raise argparse.ArgumentError(None, "Argumentos inválidos.")

    def parse_args(self, args=None, namespace=None):
        try:
            return super().parse_args(args, namespace)
        except argparse.ArgumentError:
            pass
        # Fora do except, SystemExit não herda o argumento original pelo contexto.
        super().error("Argumentos inválidos. Consulte --help.")


def main(argv: list[str] | None = None) -> int:
    parser = PairingParser(description="Gerenciar aparelhos do ELION.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("issue", help="Exibir um código válido por cinco minutos.")
    commands.add_parser("list", help="Listar aparelhos do proprietário.")
    revoke = commands.add_parser("revoke", help="Revogar um aparelho pelo ID.")
    revoke.add_argument("device_id", type=UUID)
    args = parser.parse_args(argv)

    try:
        owner = UUID(os.getenv("ELION_PAIRING_OWNER_ID", ""))
    except ValueError:
        parser.exit(2, "Configure ELION_PAIRING_OWNER_ID com o UUID já provisionado.\n")
    if not owner.int:
        parser.exit(2, "UUID de proprietário inválido.\n")
    if args.command == "issue" and not sys.stdout.isatty():
        parser.exit(2, "A emissão exige um terminal interativo.\n")

    try:
        registry = PairingRegistry(AuthStorage(), owner)
        if args.command == "issue":
            print(registry.issue())
        elif args.command == "list":
            for device in registry.list_devices():
                status = "ativo" if device.revoked_at is None else "revogado"
                print(device.device_id, status)
        elif not registry.revoke(args.device_id):
            print("Aparelho ativo não encontrado.", file=sys.stderr)
            return 1
    except (OSError, sqlite3.Error):
        print("Falha na administração local de aparelhos.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
