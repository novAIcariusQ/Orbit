"""Text rules shared by the API, the CI check and the tests.

The specification bans Cyrillic input in every platform input field. The ban is
expressed as Unicode script ranges rather than a list of letters, so the extended
Cyrillic blocks are covered too. Latin accents (a, c, a-tilde, o-tilde, e-acute)
stay allowed: they are needed by the Portuguese interface.
"""

from __future__ import annotations

import re
from typing import Any

# U+0400-U+052F, U+1C80-U+1C8F, U+2DE0-U+2DFF, U+A640-U+A69F
CYRILLIC_RE = re.compile(r"[\u0400-\u052F\u1C80-\u1C8F\u2DE0-\u2DFF\uA640-\uA69F]")

FIELD_SEPARATOR = "."


def contains_cyrillic(value: str) -> bool:
    return CYRILLIC_RE.search(value) is not None


def _child_path(prefix: str, part: object) -> str:
    return f"{prefix}{FIELD_SEPARATOR}{part}" if prefix else str(part)


def first_cyrillic_field(payload: Any, prefix: str = "") -> str | None:
    """Path of the first field containing Cyrillic, or None when there is none.

    Paths look like `title` or `fields.3.name`, which is exactly what the frontend
    needs to highlight the offending input.
    """
    if isinstance(payload, str):
        return prefix if contains_cyrillic(payload) else None

    if isinstance(payload, dict):
        for key, value in payload.items():
            key_path = _child_path(prefix, key)
            if contains_cyrillic(str(key)):
                return key_path
            found = first_cyrillic_field(value, key_path)
            if found is not None:
                return found
        return None

    if isinstance(payload, list | tuple):
        for index, value in enumerate(payload):
            found = first_cyrillic_field(value, _child_path(prefix, index))
            if found is not None:
                return found
        return None

    return None


def first_cyrillic_form_field(pairs: dict[str, list[str]]) -> str | None:
    """Name of the first query or form parameter whose name or value is Cyrillic.

    `parse_qs` wraps every value in a list, which would pollute the reported path
    with an index; the frontend needs the plain parameter name instead.
    """
    for name, values in pairs.items():
        if contains_cyrillic(name):
            return name
        for value in values:
            if contains_cyrillic(value):
                return name
    return None
