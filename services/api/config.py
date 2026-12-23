"""Env-driven settings for the Part 1 API. No hardcoded secrets or AWS IDs."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    env: str = os.getenv("NIVARAN_ENV", "dev")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    # Clarification loop: 2-3 grouped questions per turn, hard cap of 3 rounds.
    max_clarification_rounds: int = int(os.getenv("INTAKE_AGENT_MAX_CLARIFICATION_ROUNDS", "3"))
    draft_ttl_hours: int = int(os.getenv("DRAFT_TTL_HOURS", "24"))
    receipt_ttl_days: int = int(os.getenv("RECEIPT_TOKEN_TTL_DAYS", "90"))
    # Dev-only vault key; in production the identity vault is backed by AWS KMS.
    vault_dev_key: str = os.getenv("NIVARAN_VAULT_DEV_KEY", "nivaran-dev-vault-key")
    token_hash_alg: str = os.getenv("TOKEN_HASH_ALG", "sha256")


settings = Settings()

__all__ = ["Settings", "settings"]
