"""Time-based one-time passwords (TOTP) with pyotp.

The secret is stored on the user, inactive until the administrator confirms a
valid code. Verification accepts a small window of drift so a clock a step off
does not lock the administrator out.
"""

from __future__ import annotations

import pyotp

from app.core.config import get_settings

ISSUER = "Orbit"


def new_secret() -> str:
    """A base32 secret for manual entry and QR rendering."""
    return pyotp.random_base32()


def otpauth_uri(secret: str, label: str) -> str:
    return pyotp.totp.TOTP(secret).provisioning_uri(name=label, issuer_name=ISSUER)


def verify_code(secret: str, code: str) -> bool:
    return pyotp.TOTP(secret).verify(code, valid_window=1)


def issuer() -> str:
    return get_settings().app_name or ISSUER
