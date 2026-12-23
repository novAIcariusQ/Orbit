"""Anti-spam checks for the public proposal form.

The form is open to guests, so it is protected without a CAPTCHA: a honeypot, a
minimum fill time proven by a signed token, and a per-IP hourly limit. These
functions are shared with the Backend-owned `ProposalService`.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time

from app.core.config import get_settings
from app.core.redis import redis_client

RATE_PREFIX = "orbit:proposal:rate:"
_HOUR = 3600


def make_form_token() -> str:
    """A signed issue-time token: `submit` proves the form was open long enough."""
    stamp = str(int(time.time()))
    sig = _sign(stamp)
    return _b64(stamp) + "." + _b64(sig)


def elapsed_since_form_token(token: str) -> int | None:
    """Seconds since the form opened, or None when the token is forged or malformed."""
    try:
        stamp_enc, sig_enc = token.split(".", 1)
    except ValueError:
        return None
    stamp = _unb64(stamp_enc)
    if not stamp or not hmac.compare_digest(_sign(stamp), _unb64(sig_enc)):
        return None
    return int(time.time()) - int(stamp)


def honeypot_filled(value: str) -> bool:
    """The hidden `website` field is always empty for a human."""
    return bool(value)


def _rate_key(client_ip: str) -> str:
    digest = hashlib.sha256(client_ip.encode("utf-8")).hexdigest()[:16]
    return f"{RATE_PREFIX}{digest}"


async def register_proposal(client_ip: str) -> tuple[bool, int]:
    """Count one submission and answer `(allowed, retry_after_seconds)`.

    The sixth proposal within an hour is refused; `retry_after` is how many
    seconds remain until the window frees up.
    """
    settings = get_settings()
    key = _rate_key(client_ip)
    count = await redis_client.incr(key)
    if count == 1:
        await redis_client.expire(key, _HOUR)
    if count > settings.proposal_rate_limit_per_hour:
        remaining = await redis_client.ttl(key)
        return False, int(remaining) if remaining > 0 else _HOUR
    return True, 0


def _sign(value: str) -> str:
    settings = get_settings()
    return hmac.new(
        settings.secret_key.encode("utf-8"), value.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def _b64(value: str) -> str:
    return base64.urlsafe_b64encode(value.encode("utf-8")).decode("ascii").rstrip("=")


def _unb64(value: str) -> str:
    padded = value + "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return ""
