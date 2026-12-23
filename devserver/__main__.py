"""Command line: python -m devserver [--port 8100] [--real backlog people]"""

from __future__ import annotations

import argparse
import logging

import uvicorn

from app.main import app
from devserver.app import MODULES, use_dev_services


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m devserver", description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8100)
    parser.add_argument(
        "--real",
        nargs="*",
        default=[],
        choices=sorted(MODULES),
        metavar="MODULE",
        help=f"modules to run from app/services instead: {', '.join(sorted(MODULES))}",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    use_dev_services(app, frozenset(args.real))
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
