"""Authenticated GitHub REST and Projects v2 transport."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
import jwt

from app.api.errors import github_failed
from app.core.config import get_settings

API = "https://api.github.com"


class RateLimited(Exception):
    def __init__(self, delay: int) -> None:
        self.delay = delay
        super().__init__("GitHub API rate limit")


class GitHub:
    def __init__(self, http: httpx.AsyncClient, *, background: bool = False) -> None:
        self.http = http
        self.background = background
        self.tokens: dict[int, str] = {}
        self.cooldown: dict[tuple[str, bool], int] = {}

    async def request(self, method: str, path: str, token: str, **kwargs: Any) -> httpx.Response:
        url = httpx.URL(path if path.startswith("https://") else API + path)
        if url.scheme != "https" or url.host != "api.github.com" or url.port is not None:
            raise github_failed("Invalid pagination URL")
        bucket = (token, url.path == "/graphql")
        wait = self.cooldown.get(bucket, 0) - int(time.time())
        if self.background and wait > 0:
            raise RateLimited(wait)
        try:
            result = await self.http.request(
                method,
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
                **kwargs,
            )
        except httpx.HTTPError as error:
            raise github_failed("GitHub is unavailable") from error
        remaining = result.headers.get("x-ratelimit-remaining", "")
        reset = result.headers.get("x-ratelimit-reset")
        if remaining.isdigit() and int(remaining) <= 1 and reset and reset.isdigit():
            self.cooldown[bucket] = int(reset)
        if result.status_code in {403, 429} and (
            result.status_code == 429
            or result.headers.get("x-ratelimit-remaining") == "0"
            or "retry-after" in result.headers
            or "secondary rate limit" in result.text.lower()
        ):
            delay = result.headers.get("retry-after")
            seconds = int(delay) if delay and delay.isdigit() else 60
            if not delay and reset and reset.isdigit():
                seconds = max(seconds, int(reset) - int(time.time()))
            if self.background:
                raise RateLimited(seconds)
            raise github_failed("GitHub API rate limit reached. Retry the request later.")
        if result.is_error:
            raise github_failed(f"GitHub returned HTTP {result.status_code}")
        return result

    @staticmethod
    def app_jwt() -> str:
        settings = get_settings()
        if not settings.github_app_id:
            raise github_failed("GitHub App is not configured")
        now = int(time.time())
        try:
            return jwt.encode(
                {"iat": now - 60, "exp": now + 480, "iss": settings.github_app_id},
                Path(settings.github_app_private_key_file).read_bytes(),
                algorithm="RS256",
            )
        except (OSError, ValueError, jwt.PyJWTError) as error:
            raise github_failed("GitHub App signing key is unavailable") from error

    async def token(self, installation_id: int, user_token: str | None = None) -> str:
        if user_token:
            return user_token
        if installation_id not in self.tokens:
            result = await self.request(
                "POST",
                f"/app/installations/{installation_id}/access_tokens",
                self.app_jwt(),
            )
            self.tokens[installation_id] = result.json()["token"]
        return self.tokens[installation_id]

    async def pages(self, path: str, token: str, key: str | None = None) -> AsyncIterator[dict]:
        while path:
            result = await self.request("GET", path, token)
            data = result.json()
            for item in data[key] if key else data:
                yield item
            path = result.links.get("next", {}).get("url", "")

    async def graphql(self, document: str, token: str, **variables: Any) -> dict:
        result = await self.request(
            "POST",
            "/graphql",
            token,
            json={"query": document, "variables": variables},
        )
        payload = result.json()
        if any(error.get("type") == "RATE_LIMITED" for error in payload.get("errors", [])):
            if self.background:
                raise RateLimited(60)
            raise github_failed("GitHub GraphQL rate limit reached")
        if payload.get("errors") or not payload.get("data"):
            raise github_failed("GitHub rejected the Projects v2 request")
        return payload["data"]

    async def connection(
        self,
        document: str,
        token: str,
        path: tuple[str, ...],
        **variables: Any,
    ) -> AsyncIterator[dict]:
        cursor = None
        while True:
            result = await self.graphql(document, token, cursor=cursor, **variables)
            for key in path:
                result = result.get(key)
                if result is None:
                    raise github_failed("GitHub did not return the requested connection")
            for node in result["nodes"]:
                if node is not None:
                    yield node
            if not result["pageInfo"]["hasNextPage"]:
                return
            cursor = result["pageInfo"]["endCursor"]


def repository_path(login: str, name: str) -> str:
    return f"/repos/{quote(login, safe='')}/{quote(name, safe='')}"


def status_field(fields: list[dict]) -> dict | None:
    return next(
        (
            field
            for field in fields
            if field["type"] == "single_select" and field["name"].casefold() == "status"
        ),
        None,
    )


def field_text(field: dict | None, value: Any) -> Any:
    """A project field value as people read it: the option name instead of its id."""
    options = (field or {}).get("options", [])
    return next((option["name"] for option in options if option["id"] == value), value)


def project_value(row: dict) -> tuple[str | None, Any]:
    field = (row.get("field") or {}).get("id")
    for key in ("optionId", "iterationId", "date", "number", "text"):
        if key in row:
            return field, row[key]
    return None, None


FIELD = """
... on ProjectV2Field { id name dataType }
... on ProjectV2SingleSelectField { id name dataType options { id name } }
... on ProjectV2IterationField {
  id name dataType configuration { iterations { id title } completedIterations { id title } }
}
"""

ITEM_VALUE = """
... on ProjectV2ItemFieldSingleSelectValue {
  optionId field { ... on ProjectV2SingleSelectField { id } }
}
... on ProjectV2ItemFieldIterationValue {
  iterationId field { ... on ProjectV2IterationField { id } }
}
... on ProjectV2ItemFieldDateValue { date field { ... on ProjectV2Field { id } } }
... on ProjectV2ItemFieldNumberValue { number field { ... on ProjectV2Field { id } } }
... on ProjectV2ItemFieldTextValue { text field { ... on ProjectV2Field { id } } }
"""

PAGE = "pageInfo { hasNextPage endCursor }"
PROJECTS = (
    "query($login:String!, $cursor:String) { organization(login:$login) {"
    " projectsV2(first:50, after:$cursor) { nodes { id title } " + PAGE + " } } }"
)
FIELDS = (
    "query($id:ID!, $cursor:String) { node(id:$id) { ... on ProjectV2 {"
    " fields(first:100, after:$cursor) { nodes { " + FIELD + " } " + PAGE + " } } } }"
)
ITEM = (
    "id isArchived project { id title }"
    " content { __typename ... on Issue { id number repository { databaseId } }"
    " ... on DraftIssue { id title body createdAt updatedAt creator { login } } }"
    " fieldValues(first:25) { nodes { " + ITEM_VALUE + " } " + PAGE + " }"
)
ITEMS = (
    "query($id:ID!, $cursor:String) { node(id:$id) { ... on ProjectV2 {"
    " items(first:40, after:$cursor) { nodes { " + ITEM + " } " + PAGE + " } } } }"
)
ITEM_BY_ID = "query($id:ID!) { node(id:$id) { ... on ProjectV2Item { " + ITEM + " } } }"
VALUES = (
    "query($id:ID!, $cursor:String) { node(id:$id) { ... on ProjectV2Item {"
    " fieldValues(first:100, after:$cursor) { nodes { " + ITEM_VALUE + " } " + PAGE + " } } } }"
)


async def item_values(client: GitHub, token: str, item_id: str) -> dict[str, Any]:
    values = {}
    async for row in client.connection(VALUES, token, ("node", "fieldValues"), id=item_id):
        field, value = project_value(row)
        if field is not None:
            values[field] = value
    return values
