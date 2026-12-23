"""Server-side Cyrillic ban.

The browser blocks Cyrillic input, but the server must never rely on that: the
specification calls the server check mandatory and says it is not replaced by the
browser one. Every request is inspected independently and a request carrying
Cyrillic is rejected with HTTP 422 plus the path of the offending field.

Two details make this middleware delicate:

* GitHub webhooks arrive as JSON and may legitimately contain Cyrillic (issue
  titles, comments authored in Russian). Their paths are exempt, otherwise the
  platform would reject real webhook payloads.
* Exempt paths must not have their body read here: the webhook signature is
  computed over the raw bytes, so the body has to reach the handler untouched.

For inspected requests the body is read once, checked, and replayed to the
application as if nothing had happened.

The guard must recognise JSON at least as generously as FastAPI does, or a request
could slip past it: FastAPI also parses `application/*+json`, a body without any
Content-Type, and UTF-16. A body too large to inspect is refused, not waved through.
"""

from __future__ import annotations

import json
from urllib.parse import parse_qs

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.text import first_cyrillic_field, first_cyrillic_form_field

FORM_CONTENT_TYPES = ("application/x-www-form-urlencoded",)
BODY_CHECK_LIMIT = 8 * 1024 * 1024
# The value the user saw in GitHub comes back only to be compared and is never stored.
# With the ban on it, imported Cyrillic in a project field could not be replaced.
ECHOED_FIELD = "expected_value"


class CyrillicGuardMiddleware:
    """Pure ASGI middleware, so it works before FastAPI parses anything."""

    def __init__(self, app: ASGIApp, exempt_prefixes: tuple[str, ...] = ()) -> None:
        self.app = app
        self.exempt_prefixes = exempt_prefixes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or self._is_exempt(scope.get("path", "")):
            await self.app(scope, receive, send)
            return

        query = scope.get("query_string", b"").decode("utf-8", "replace")
        field = first_cyrillic_form_field(parse_qs(query))
        if field is not None:
            await self._reject(send, field)
            return

        content_type = self._content_type(scope)
        if _is_json(content_type) or content_type in FORM_CONTENT_TYPES:
            body, messages = await self._read_body(receive)
            if len(body) > BODY_CHECK_LIMIT:
                await self._send_json(
                    send, 413, {"detail": "Request body is too large", "code": "body_too_large"}
                )
                return
            field = self._first_bad_field(body, content_type)
            if field is not None:
                await self._reject(send, field)
                return
            receive = _replay(body, messages, receive)

        await self.app(scope, receive, send)

    def _is_exempt(self, path: str) -> bool:
        return any(path.startswith(prefix) for prefix in self.exempt_prefixes)

    @staticmethod
    def _content_type(scope: Scope) -> str:
        for name, value in scope.get("headers", []):
            if name == b"content-type":
                return value.decode("latin-1").split(";")[0].strip().lower()
        return ""

    @staticmethod
    async def _read_body(receive: Receive) -> tuple[bytes, list[Message]]:
        body = b""
        messages: list[Message] = []

        while True:
            message = await receive()
            messages.append(message)
            if message["type"] != "http.request":
                break
            body += message.get("body", b"")
            if not message.get("more_body", False) or len(body) > BODY_CHECK_LIMIT:
                break

        return body, messages

    @staticmethod
    def _first_bad_field(body: bytes, content_type: str) -> str | None:
        if not body:
            return None

        try:
            if _is_json(content_type):
                # Bytes, not text: json.loads detects UTF-16 and UTF-32 like FastAPI does.
                payload = json.loads(body)
                if isinstance(payload, dict):
                    payload.pop(ECHOED_FIELD, None)
                return first_cyrillic_field(payload)
            return first_cyrillic_form_field(parse_qs(body.decode("utf-8")))
        except ValueError:
            # Malformed JSON or text is FastAPI's problem, not this middleware's.
            return None

    async def _reject(self, send: Send, field: str | None) -> None:
        await self._send_json(
            send,
            422,
            {
                "detail": "Cyrillic characters are not allowed",
                "code": "cyrillic_not_allowed",
                # A bare string body has an empty path: name it explicitly.
                "field": field or "body",
            },
        )

    @staticmethod
    async def _send_json(send: Send, status: int, content: dict[str, str]) -> None:
        payload = json.dumps(content).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(payload)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": payload})


def _is_json(content_type: str) -> bool:
    return content_type in ("", "application/json") or (
        content_type.startswith("application/") and content_type.endswith("+json")
    )


def _replay(body: bytes, messages: list[Message], receive: Receive) -> Receive:
    """Hand the body back to the application, then fall through to the original."""
    sent = False

    async def replay() -> Message:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        for message in messages:
            if message["type"] != "http.request":
                return message
        return await receive()

    return replay
