"""GitHub's signed webhook receiver (outside the browser API)."""

import hashlib
import hmac
import json
from typing import Annotated

from fastapi import APIRouter, Header, Request, Response
from redis.exceptions import RedisError

from app.api.errors import ApiError
from app.core.config import get_settings
from app.core.jobs import GitHubWebhook, enqueue

router = APIRouter()
EVENTS = {
    "issues",
    "issue_comment",
    "label",
    "milestone",
    "projects_v2_item",
    "projects_v2",
    "repository",
    "member",
    "membership",
    "organization",
    "installation",
    "installation_repositories",
}


@router.post("/api/webhooks/github", status_code=202, include_in_schema=False)
async def github_webhook(
    request: Request,
    x_github_event: Annotated[str, Header(max_length=100)],
    x_github_delivery: Annotated[str, Header(min_length=1, max_length=100)],
    x_hub_signature_256: Annotated[str, Header(max_length=100)] = "",
) -> Response:
    secret = get_settings().github_webhook_secret
    if not secret:
        raise ApiError(503, "not_configured", "GitHub webhooks are not configured")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 8 * 1024 * 1024:
            raise ApiError(413, "body_too_large", "Webhook body is too large")
        body.extend(chunk)
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if not x_hub_signature_256.isascii() or not hmac.compare_digest(expected, x_hub_signature_256):
        raise ApiError(401, "invalid_signature", "Invalid GitHub webhook signature")
    if x_github_event not in EVENTS:
        return Response(status_code=202)
    try:
        payload = json.loads(body)
    except (ValueError, UnicodeError) as error:
        raise ApiError(400, "invalid_payload", "Invalid GitHub webhook body") from error
    if not isinstance(payload, dict):
        raise ApiError(400, "invalid_payload", "Webhook body must be an object")
    try:
        await enqueue(
            "process_github_webhook",
            x_github_delivery,
            x_github_event,
            GitHubWebhook(payload),
            job_id=f"orbit:github:delivery:{x_github_delivery}",
        )
    except RedisError as error:
        raise ApiError(503, "queue_unavailable", "GitHub queue is unavailable") from error
    return Response(status_code=202)
