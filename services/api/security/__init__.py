"""Deterministic privacy firewall: PII scrubber, blind relay, KMS vault interface."""

from .blind_relay import new_relay_alias
from .kms_vault import KmsVault, KmsVaultInterface, LocalDevVault, build_default_vault
from .pii_scrubber import ScrubResult, embedding_text, scrub, scrub_text

__all__ = [
    "new_relay_alias",
    "KmsVault",
    "KmsVaultInterface",
    "LocalDevVault",
    "build_default_vault",
    "ScrubResult",
    "scrub",
    "scrub_text",
    "embedding_text",
]
