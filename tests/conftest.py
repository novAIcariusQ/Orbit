"""Shared test environment."""

from __future__ import annotations

import os

# Defaults so the tests run without .env, both locally and in CI.
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://orbit:orbit@localhost:5432/orbit")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
