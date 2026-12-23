"""Password hashing with Argon2id.

Argon2id is the memory-hard winner of the Password Hashing Competition and the
recommended algorithm in the specification for the administrator password. bcrypt
is accepted as an alternative there; we use Argon2id.
"""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, VerifyMismatchError, InvalidHashError):
        return False
