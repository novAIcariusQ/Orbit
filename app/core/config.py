"""Application settings, read from environment variables and .env."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Single source of configuration. Secrets come from the environment only."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- general ---
    app_name: str = "Orbit"
    environment: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    domain: str = "localhost"
    acme_email: str = "admin@example.com"
    tz: str = "UTC"

    # --- storage ---
    database_url: str = "postgresql+asyncpg://orbit:orbit@db:5432/orbit"
    redis_url: str = "redis://redis:6379/0"

    # --- sessions and secrets ---
    secret_key: str = "change-me-please"
    session_cookie_name: str = "orbit_session"
    session_ttl_days: int = 14
    admin_session_ttl_hours: int = 12
    # Fernet key (urlsafe base64 of 32 bytes) for GitHub OAuth tokens.
    # Generate with: python -m app.cli generate-secrets
    token_encryption_key: str = ""

    # --- GitHub App ---
    github_app_id: str = ""
    github_app_slug: str = ""
    github_app_private_key_file: str = "./secrets/github-app.pem"
    github_webhook_secret: str = ""
    github_client_id: str = ""
    github_client_secret: str = ""
    github_oauth_redirect_uri: str = ""

    # --- mail (login codes) ---
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "orbit@example.org"
    smtp_starttls: bool = True

    # --- authentication ---
    login_code_ttl_minutes: int = 15
    admin_max_failed_logins: int = 5
    admin_lockout_minutes: int = 15
    # Per-IP limits: many failed sign-ins from one address, and many e-mail codes
    # requested from one address (to keep the mailbox from being spammed).
    login_ip_max_failures: int = 20
    login_ip_window_minutes: int = 15
    email_code_ip_rate_limit_per_hour: int = 10

    # --- public forms (anti-spam) ---
    proposal_rate_limit_per_hour: int = 5
    proposal_min_fill_seconds: int = 3

    # --- perimeter protection ---
    # Origins allowed to call the API from a browser. Empty means same-origin only.
    cors_origins: list[str] = []
    # GitHub webhooks carry Cyrillic in issue titles, so their paths are exempt.
    cyrillic_exempt_prefixes: list[str] = ["/api/webhooks"]

    # --- backups ---
    backup_interval_seconds: int = 86400
    backup_retention_days: int = 7

    # --- local debugging ---
    api_port: int = 8000

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    def missing_secrets(self) -> list[str]:
        """Names of required values that are still empty (used by the CLI)."""
        required = {
            "SECRET_KEY": self.secret_key,
            "TOKEN_ENCRYPTION_KEY": self.token_encryption_key,
            "GITHUB_APP_ID": self.github_app_id,
            "GITHUB_WEBHOOK_SECRET": self.github_webhook_secret,
            "GITHUB_CLIENT_ID": self.github_client_id,
            "GITHUB_CLIENT_SECRET": self.github_client_secret,
        }
        if self.is_production:
            required["SMTP_HOST"] = self.smtp_host
        return [
            name
            for name, value in required.items()
            if not value or value == "change-me-please"
        ]


@lru_cache
def get_settings() -> Settings:
    """Settings are read once per process."""
    return Settings()
