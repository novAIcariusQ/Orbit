"""What every service gets: a database session scoped to the request."""

# No `from __future__ import annotations` here: FastAPI cannot resolve string
# annotations on the constructor of a class used as a dependency.
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session


class Service:
    def __init__(self, session: Annotated[AsyncSession, Depends(get_session)]) -> None:
        self.session = session
