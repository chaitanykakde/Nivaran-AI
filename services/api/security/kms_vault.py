"""Isolated encrypted identity vault interface.

Logged-in / WhatsApp contacts are stored in an ISOLATED vault, encrypted at
rest, and are never joined to grievance rows or passed to LLM prompts. Part 1
ships the interface plus a dev-only local implementation; production is backed
by AWS KMS (deferred).
"""

from __future__ import annotations

import base64
import hashlib
import json
from abc import ABC, abstractmethod


class KmsVaultInterface(ABC):
    """Contract for the identity vault. Keeps raw identity out of plaintext."""

    @abstractmethod
    def put_identity(self, subject_ref: str, identity: dict) -> str:
        """Encrypt and store an identity; return the opaque subject_ref key."""

    @abstractmethod
    def get_identity(self, subject_ref: str) -> dict | None:
        """Decrypt and return a stored identity, or None if absent."""


def _keystream(key: str, n: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < n:
        out.extend(hashlib.sha256(f"{key}:{counter}".encode()).digest())
        counter += 1
    return bytes(out[:n])


class LocalDevVault(KmsVaultInterface):
    """DEV-ONLY vault. Reversible SHA-256 keystream XOR + base64.

    This is NOT production-grade cryptography — it exists so the vault interface
    and isolation can be exercised offline. Production uses AWS KMS envelope
    encryption via :class:`KmsVault`.
    """

    def __init__(self, dev_key: str) -> None:
        self._dev_key = dev_key
        self._store: dict[str, str] = {}  # subject_ref -> ciphertext (isolated)

    def _encrypt(self, plaintext: str) -> str:
        raw = plaintext.encode("utf-8")
        xored = bytes(b ^ k for b, k in zip(raw, _keystream(self._dev_key, len(raw))))
        return base64.b64encode(xored).decode("ascii")

    def _decrypt(self, ciphertext: str) -> str:
        xored = base64.b64decode(ciphertext.encode("ascii"))
        raw = bytes(b ^ k for b, k in zip(xored, _keystream(self._dev_key, len(xored))))
        return raw.decode("utf-8")

    def put_identity(self, subject_ref: str, identity: dict) -> str:
        self._store[subject_ref] = self._encrypt(json.dumps(identity, sort_keys=True))
        return subject_ref

    def get_identity(self, subject_ref: str) -> dict | None:
        ct = self._store.get(subject_ref)
        if ct is None:
            return None
        return json.loads(self._decrypt(ct))

    def has(self, subject_ref: str) -> bool:
        return subject_ref in self._store


class KmsVault(KmsVaultInterface):
    """Production AWS KMS-backed vault. Deferred to a later pass (needs boto3)."""

    def __init__(self, kms_key_id: str | None = None) -> None:
        self._kms_key_id = kms_key_id

    def put_identity(self, subject_ref: str, identity: dict) -> str:  # pragma: no cover
        raise NotImplementedError("AWS KMS vault is deferred to a later pass")

    def get_identity(self, subject_ref: str) -> dict | None:  # pragma: no cover
        raise NotImplementedError("AWS KMS vault is deferred to a later pass")


def build_default_vault(dev_key: str) -> KmsVaultInterface:
    """Return the vault appropriate for the current environment (dev → local)."""
    return LocalDevVault(dev_key=dev_key)


__all__ = [
    "KmsVaultInterface",
    "LocalDevVault",
    "KmsVault",
    "build_default_vault",
]
