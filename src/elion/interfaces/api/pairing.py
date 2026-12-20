"""Pareamento para um proprietário previamente provisionado no servidor."""

import base64
import hashlib
import re
import secrets
from uuid import UUID

from elion.interfaces.api.auth_storage import AuthStorage, Device


CODE_TTL_SECONDS = 300
MAX_ATTEMPTS = 5
CODE_FORMAT = re.compile(r"[A-Z2-7]{16}|[A-Z2-7]{4}(-[A-Z2-7]{4}){3}")


def _digest(code: str) -> bytes:
    return hashlib.sha256(code.replace("-", "").encode("ascii")).digest()


class PairingRegistry:
    def __init__(self, storage: AuthStorage, owner_id: UUID):
        if not isinstance(owner_id, UUID) or owner_id.int == 0:
            raise ValueError("Proprietário não provisionado.")
        self.storage = storage
        self.owner_id = owner_id

    def issue(self) -> str:
        """Entregue o código uma única vez ao operador local."""
        code = base64.b32encode(secrets.token_bytes(10)).decode("ascii")
        self.storage.replace_code(
            self.owner_id, _digest(code), CODE_TTL_SECONDS, MAX_ATTEMPTS
        )
        return "-".join(code[i:i + 4] for i in range(0, 16, 4))

    def pair(self, code: str) -> Device | None:
        digest = None
        if isinstance(code, str) and CODE_FORMAT.fullmatch(code):
            digest = _digest(code)
        return self.storage.consume_code(self.owner_id, digest)

    def list_devices(self) -> list[Device]:
        return self.storage.list_devices(self.owner_id)

    def revoke(self, device_id: UUID) -> bool:
        return self.storage.revoke(self.owner_id, device_id)
