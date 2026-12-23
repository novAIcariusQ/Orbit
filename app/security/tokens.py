"""Random tokens and encryption of GitHub OAuth tokens.

Three kinds of secret pass through this module:

* random tokens (session ids, guest links, e-mail codes and links, proposal
  status links) - generated with `secrets` and stored only as SHA-256 where the
  specification demands it;
* the GitHub user-to-server token - stored encrypted with Fernet under
  `TOKEN_ENCRYPTION_KEY`, so a database leak cannot turn into write access to
  GitHub.
"""

from __future__ import annotations

import base64
import hashlib
import secrets

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def random_token(nbytes: int = 32) -> str:
    """A URL-safe token of at least `nbytes` random bytes (256 bits by default)."""
    return secrets.token_urlsafe(nbytes)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _fernet() -> Fernet:
    settings = get_settings()
    if not settings.token_encryption_key:
        raise RuntimeError("TOKEN_ENCRYPTION_KEY is empty; set it before using token encryption")
    return Fernet(settings.token_encryption_key.encode("utf-8"))


def encrypt_token(token: str) -> str:
    """Encrypt an OAuth token for storage. Never returns the input unchanged."""
    return _fernet().encrypt(token.encode("utf-8")).decode("ascii")


def decrypt_token(encrypted: str | None) -> str | None:
    """Decrypt a stored OAuth token; None for an empty value."""
    if not encrypted:
        return None
    try:
        return _fernet().decrypt(encrypted.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        # A rotated key cannot read an old token: treat it as missing rather than
        # fail every request of that user.
        return None


def decode_base64_secret(value: str) -> bytes:
    """Helper for `SECRET_KEY`-style values that travel as base64 (up.ps1)."""
    return base64.urlsafe_b64decode(value.encode("ascii"))
