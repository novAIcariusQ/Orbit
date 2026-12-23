"""Serving the interface: one HTML page and its static files.

The interface is a single page: every address outside /api answers with the same
index.html and the browser draws the right screen. There is no build step. Static
files live under /static/<version>/, where the version is a hash of their contents,
so browsers may cache them forever and still get a new release at once.
"""

from __future__ import annotations

import hashlib
import mimetypes
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
STATIC_FOLDERS = ("css", "js", "locales", "vendor")

CONTENT_SECURITY_POLICY = "; ".join(
    (
        "default-src 'none'",
        "script-src 'self'",
        "connect-src 'self'",
        # Cytoscape.js adds a style element of its own.
        "style-src 'self' 'unsafe-inline'",
        # Avatars and pictures inside issues come from GitHub and other hosts.
        "img-src 'self' https: data: blob:",
        "form-action 'self'",
        "base-uri 'none'",
        "frame-ancestors 'none'",
    )
)
PAGE_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "Cache-Control": "no-cache",
    # Internal platform: nothing here belongs in a search engine, guest pages least of all.
    "X-Robots-Tag": "noindex, nofollow",
}

# Windows may map .js to text/plain in the registry, and browsers refuse such modules.
mimetypes.add_type("text/javascript", ".js")


class CachedStaticFiles(StaticFiles):
    def __init__(self, *, cache_control: str, **options) -> None:
        super().__init__(**options)
        self.cache_control = cache_control

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = self.cache_control
        return response


def _version() -> str:
    digest = hashlib.sha256()
    for folder in STATIC_FOLDERS:
        for path in sorted((FRONTEND / folder).rglob("*")):
            if path.is_file():
                digest.update(path.relative_to(FRONTEND).as_posix().encode())
                digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def _page(static_root: str) -> str:
    return (FRONTEND / "index.html").read_text(encoding="utf-8").replace("{{static}}", static_root)


def install_frontend(app: FastAPI) -> None:
    """Call after every other route: the page answers to any address left."""
    is_production = get_settings().is_production
    static_root = f"/static/{_version()}" if is_production else "/static/dev"
    cache_control = "public, max-age=31536000, immutable" if is_production else "no-cache"
    for folder in STATIC_FOLDERS:
        app.mount(
            f"{static_root}/{folder}",
            CachedStaticFiles(directory=FRONTEND / folder, cache_control=cache_control),
        )
    page = _page(static_root) if is_production else None

    @app.get("/{path:path}", response_class=HTMLResponse, include_in_schema=False)
    async def page_for_any_address(path: str) -> HTMLResponse:
        if path.startswith(("api/", "static/")):
            raise HTTPException(404)
        # Development reads the file every time, so edits show up on reload.
        return HTMLResponse(page or _page(static_root), headers=PAGE_HEADERS)
