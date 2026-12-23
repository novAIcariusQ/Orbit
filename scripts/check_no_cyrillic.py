"""Fail when a file in the repository contains Cyrillic characters.

The repository is ASCII-only by decision; Latin accents (pt.json) stay allowed, and
so does the Russian guide for the team, docs/guide-ru.md.
The Cyrillic definition is shared with the runtime guard in app/core/text.py, so
the check and the server-side ban can never drift apart.

Usage:
    python scripts/check_no_cyrillic.py            # scan the repository
    python scripts/check_no_cyrillic.py path ...   # scan selected files or folders
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.text import CYRILLIC_RE  # noqa: E402

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    ".pylibs",
    "node_modules",
    "vendor",  # third-party code, e.g. the HTML entity table of markdown-it
    "backups",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
}

SKIP_FILES = {ROOT / "docs" / "guide-ru.md"}

SKIP_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".pdf",
    ".gz",
    ".zip",
    ".woff",
    ".woff2",
}


def _relative(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _iter_files(target: Path) -> Iterator[Path]:
    if target.is_file():
        yield target
        return

    for path in sorted(target.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path in SKIP_FILES or path.suffix.lower() in SKIP_SUFFIXES:
            continue
        yield path


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None


def main(argv: list[str] | None = None) -> int:
    targets = [Path(item) for item in (argv or [])] or [ROOT]
    offenders: list[str] = []

    for target in targets:
        for path in _iter_files(target):
            text = _read(path)
            if text is None:
                continue
            match = CYRILLIC_RE.search(text)
            if match is not None:
                line = text.count("\n", 0, match.start()) + 1
                offenders.append(f"{_relative(path)}:{line}")

    if offenders:
        print("Cyrillic characters found in an ASCII-only repository:")
        for item in offenders:
            print(f"  {item}")
        return 1

    print("No Cyrillic characters found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
