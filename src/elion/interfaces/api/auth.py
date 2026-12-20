"""Protocolo v1: ponto P-256 X9.62 não comprimido e assinatura ECDSA em DER."""

import hashlib
import json
from dataclasses import dataclass
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from elion.interfaces.api.auth_storage import AuthStorage, Challenge


@dataclass(frozen=True)
class Identity:
    owner_id: UUID

    @property
    def user_id(self) -> str:
        return str(self.owner_id)


def valid_challenge(challenge: Challenge) -> bool:
    return (
        isinstance(challenge, Challenge)
        and isinstance(challenge.device_id, UUID)
        and isinstance(challenge.nonce, bytes)
        and len(challenge.nonce) == 32
    )


def signed_message(
    challenge: Challenge, purpose: str, method: str, path: str, body: bytes
) -> bytes:
    """Array JSON compacto em UTF-8, hexadecimal minúsculo e corpo em bytes exatos."""
    fields = [
        "elion-v1", str(challenge.device_id), challenge.nonce.hex(),
        purpose, method, path, hashlib.sha256(body).hexdigest(),
    ]
    return json.dumps(fields, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def public_point(key: bytes) -> ec.EllipticCurvePublicKey | None:
    if not isinstance(key, bytes) or len(key) != 65 or key[0] != 4:
        return None
    try:
        return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), key)
    except ValueError:
        return None


def verify(key: bytes, message: bytes, signature: bytes) -> bool:
    point = public_point(key)
    if point is None or not isinstance(signature, bytes) or not 8 <= len(signature) <= 72:
        return False
    try:
        point.verify(signature, message, ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError):
        return False
    return True


def authenticate(
    storage: AuthStorage, challenge: Challenge, signature: bytes, *,
    method: str, path: str, body: bytes,
) -> Identity | None:
    if not valid_challenge(challenge) or not isinstance(body, bytes):
        return None
    if not all(isinstance(s, str) and s and s.isprintable() for s in (method, path)):
        return None
    key = storage.active_key(challenge.device_id)
    if key is None:
        return None
    message = signed_message(challenge, "authenticate", method, path, body)
    if not verify(key, message, signature):
        return None
    owner = storage.finish_authentication(challenge, key)
    return Identity(owner) if owner else None
