"""Pareamento para um proprietário previamente provisionado no servidor."""

import base64
import hashlib
import re
import secrets
from uuid import UUID

from elion.interfaces.api.auth import public_point, signed_message, valid_challenge, verify
from elion.interfaces.api.auth_storage import AuthStorage, Challenge, Device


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

    def challenge(self, public_key: bytes) -> Challenge | None:
        if public_point(public_key) is None:
            return None
        return self.storage.registration_challenge(self.owner_id, public_key)

    def pair(
        self, code: str, public_key: bytes, challenge: Challenge, signature: bytes
    ) -> Device | None:
        if not valid_challenge(challenge):
            return None
        if not isinstance(code, str) or len(code) > 19 or not code.isprintable():
            return None
        # No registro, o corpo assinado é o código em UTF-8. A chave é vinculada
        # ao desafio no servidor e a prova viaja separadamente do corpo.
        message = signed_message(challenge, "pair", "POST", "/auth/pair", code.encode("utf-8"))
        if not verify(public_key, message, signature):
            return None
        digest = None
        if CODE_FORMAT.fullmatch(code):
            digest = _digest(code)
        return self.storage.finish_registration(self.owner_id, digest, challenge, public_key)

    def list_devices(self) -> list[Device]:
        return self.storage.list_devices(self.owner_id)

    def revoke(self, device_id: UUID) -> bool:
        return self.storage.revoke(self.owner_id, device_id)
