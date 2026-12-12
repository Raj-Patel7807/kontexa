"""Application configuration management using Pydantic Settings.

Enforces typed configuration loading from environment variables,
with strict fail-fast validation for production environments.
"""

import os
import ssl
import urllib.parse
from pathlib import Path
from typing import Literal

from pydantic import Field, computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _origin(url: str) -> str:
    """Scheme, host and port of a URL, lower-cased."""
    parts = urllib.parse.urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()


class Settings(BaseSettings):
    """Application settings class loaded from environment variables."""

    model_config = SettingsConfigDict(
        # KONTEXA_ENV_FILE overrides the dotenv path; an empty value disables it (tests).
        env_file=os.environ.get("KONTEXA_ENV_FILE", ".env") or None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application metadata
    app_name: str = Field(default="Kontexa Backend", description="Application name")
    app_version: str = Field(default="0.1.0", description="Application version")
    app_env: Literal["development", "staging", "production", "test"] = Field(
        default="development", description="Current execution environment"
    )
    api_v1_prefix: str = Field(default="/api/v1", description="Prefix for version 1 API endpoints")
    debug: bool = Field(default=False, description="Debug mode toggle")
    log_level: str = Field(default="INFO", description="Logging output level")

    # Network bind settings
    host: str = Field(default="0.0.0.0", description="API server host bind address")
    port: int = Field(default=8000, description="API server port bind address")

    # PostgreSQL database settings
    database_url: str = Field(
        description="Async SQLAlchemy database connection string",
    )
    database_pool_size: int = Field(
        default=5,
        description="SQLAlchemy connection pool size (keep low for cloud free tier)",
    )
    database_max_overflow: int = Field(
        default=10,
        description="Maximum overflow connections beyond pool_size",
    )
    database_ca_cert: str | None = Field(
        default=None,
        description="Absolute path to the CA certificate for SSL database connections (Aiven)",
    )
    database_ssl_mode: Literal["disable", "require"] = Field(
        default="disable",
        description="TLS mode for database connections; use require for Aiven/cloud",
    )

    # Redis cache and queue settings
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        description="Redis server connection string",
    )
    health_check_timeout_seconds: float = Field(
        default=2.0,
        gt=0,
        description="Maximum time allowed for each dependency health check",
    )

    # Cross-Origin Resource Sharing (CORS)
    cors_origins: list[str] = Field(
        default=["http://localhost:3000"],
        description="Allowed CORS origin domains",
    )

    # AI Provider & Gateway configuration
    ai_default_provider: Literal["mock", "openai", "gemini"] = Field(
        default="mock",
        description="Default AI provider adapter ('mock', 'openai', or 'gemini')",
    )
    gemini_api_key: str | None = Field(
        default=None,
        description="Google Gemini API key (server-side only)",
    )
    gemini_model: str = Field(
        default="gemini-3.6-flash",
        description="Gemini chat model used when AI_DEFAULT_PROVIDER=gemini",
    )
    gemini_embedding_model: str = Field(
        default="gemini-embedding-2",
        description="Gemini embedding model used when AI_DEFAULT_PROVIDER=gemini (1536-d)",
    )
    gemini_api_base: str = Field(
        default="https://generativelanguage.googleapis.com/v1beta",
        description="Google Gemini Generative Language REST API base URL",
    )
    ai_default_chat_model: str = Field(
        default="gpt-4o-mini",
        description="Default chat completion model identifier",
    )
    ai_default_embedding_model: str = Field(
        default="text-embedding-3-small",
        description="Default vector embedding model identifier",
    )
    ai_request_timeout_seconds: float = Field(
        default=30.0,
        gt=0,
        description="Maximum timeout in seconds for outbound AI provider API requests",
    )
    ai_max_retries: int = Field(
        default=3,
        ge=0,
        description="Maximum number of retry attempts for transient AI provider errors",
    )
    ai_retry_backoff_factor: float = Field(
        default=1.5,
        ge=1.0,
        description="Exponential backoff factor for retrying AI provider calls",
    )
    ai_max_prompt_chars: int = Field(
        default=32000,
        gt=0,
        description="Maximum allowed character length for incoming chat prompts",
    )
    ai_context_window_max_messages: int = Field(
        default=20,
        ge=2,
        le=100,
        description="Maximum number of historical conversation messages to include in LLM context",
    )
    ai_context_window_max_chars: int = Field(
        default=24000,
        ge=1000,
        description="Maximum aggregate character budget for historical conversation turns",
    )
    openai_api_key: str | None = Field(
        default=None,
        description="OpenAI API key (stored strictly server-side, never exposed to clients)",
    )
    openai_api_base: str = Field(
        default="https://api.openai.com/v1",
        description="Base URL for OpenAI API or compatible endpoint",
    )

    # Session & Authentication security settings
    session_cookie_name: str = Field(
        default="kontexa_session",
        description="Name of the HTTP-only session cookie",
    )
    session_max_age_seconds: int = Field(
        default=30 * 24 * 60 * 60,  # 30 days
        description="Session validity lifetime in seconds",
    )
    session_cookie_secure: bool = Field(
        default=False,
        description="Enforce Secure flag on cookies (defaults to True in production)",
    )
    session_cookie_samesite: Literal["lax", "strict", "none"] = Field(
        default="lax",
        description="SameSite cookie policy",
    )
    csrf_secret: str = Field(
        default="dev-csrf-secret-change-in-production-kontexa-secure",
        description="Secret key used for signing/verifying double-submit CSRF tokens",
    )
    connector_encryption_key: str = Field(
        default="kontexa-dev-connector-encryption-key-32b!",
        description="AES-256 master key for encrypting integration OAuth tokens at rest",
    )
    github_client_id: str | None = Field(
        default=None,
        description="GitHub OAuth App or GitHub App client ID",
    )
    github_client_secret: str | None = Field(
        default=None,
        description="GitHub OAuth App or GitHub App client secret (stored server-side only)",
    )
    github_webhook_secret: str | None = Field(
        default="dev-github-webhook-secret-kontexa",
        description="HMAC SHA-256 secret for validating inbound GitHub webhook payloads",
    )
    github_redirect_uri: str = Field(
        default="http://localhost:3000/connectors/github/callback",
        description="Authorized OAuth redirect URI for GitHub connector",
    )
    linear_client_id: str | None = Field(
        default=None,
        description="Linear OAuth App client ID",
    )
    linear_client_secret: str | None = Field(
        default=None,
        description="Linear OAuth App client secret (stored server-side only)",
    )
    linear_webhook_secret: str | None = Field(
        default="dev-linear-webhook-secret-kontexa",
        description="HMAC SHA-256 secret for validating inbound Linear webhook payloads",
    )
    linear_redirect_uri: str = Field(
        default="http://localhost:3000/connectors/linear/callback",
        description="Authorized OAuth redirect URI for Linear connector",
    )
    google_client_id: str | None = Field(
        default=None,
        description="Google OAuth 2.0 / OIDC client ID",
    )
    google_client_secret: str | None = Field(
        default=None,
        description="Google OAuth 2.0 / OIDC client secret (server-side only)",
    )
    google_redirect_uri: str = Field(
        default="http://localhost:3000/auth/google/callback",
        description="Authorized OAuth redirect URI for Google OIDC login",
    )
    github_login_redirect_uri: str = Field(
        default="http://localhost:3000/auth/github/callback",
        description="Authorized OAuth redirect URI for GitHub user login",
    )

    @model_validator(mode="after")
    def use_provider_model_defaults(self) -> "Settings":
        """With Gemini selected, default to Gemini models instead of the OpenAI model ids."""
        if self.ai_default_provider == "gemini":
            if "ai_default_chat_model" not in self.model_fields_set:
                self.ai_default_chat_model = self.gemini_model
            if "ai_default_embedding_model" not in self.model_fields_set:
                self.ai_default_embedding_model = self.gemini_embedding_model
        return self

    @model_validator(mode="after")
    def validate_production_invariants(self) -> "Settings":
        """Fail fast if insecure settings are configured in production environment."""
        if self.app_env == "production":
            if self.debug:
                raise ValueError("DEBUG must be False in production environment.")

            if self.database_ssl_mode != "require":
                raise ValueError("DATABASE_SSL_MODE must be 'require' in production environment.")

            for origin in self.cors_origins:
                if origin == "*":
                    raise ValueError(
                        "CORS wildcard '*' is strictly prohibited in production environment."
                    )
                if "localhost" in origin or "127.0.0.1" in origin:
                    raise ValueError(
                        f"Insecure local CORS origin '{origin}' is not permitted in production."
                    )

            if "localhost" in self.database_url or "127.0.0.1" in self.database_url:
                raise ValueError(
                    "DATABASE_URL must point to a remote managed database in production."
                )

            if not self.session_cookie_secure:
                self.session_cookie_secure = True

            # Cross-origin deployments (Vercel -> Render) require SameSite=None
            if self.session_cookie_samesite == "lax":
                self.session_cookie_samesite = "none"

            if self.csrf_secret == "dev-csrf-secret-change-in-production-kontexa-secure":
                raise ValueError("CSRF_SECRET must be changed from the dev default in production.")

            if self.connector_encryption_key == "kontexa-dev-connector-encryption-key-32b!":
                raise ValueError(
                    "CONNECTOR_ENCRYPTION_KEY must be changed from the dev default in production."
                )

            if self.github_webhook_secret == "dev-github-webhook-secret-kontexa":
                raise ValueError(
                    "GITHUB_WEBHOOK_SECRET must be changed from the dev default in production."
                )

            for name, value in (
                ("CSRF_SECRET", self.csrf_secret),
                ("CONNECTOR_ENCRYPTION_KEY", self.connector_encryption_key),
            ):
                if len(value) < 32:
                    raise ValueError(f"{name} must be at least 32 characters in production.")

            # Each configured OAuth provider must redirect to the public HTTPS frontend.
            redirects = (
                (self.google_client_id, "GOOGLE_REDIRECT_URI", self.google_redirect_uri),
                (
                    self.github_client_id,
                    "GITHUB_LOGIN_REDIRECT_URI",
                    self.github_login_redirect_uri,
                ),
                (self.github_client_id, "GITHUB_REDIRECT_URI", self.github_redirect_uri),
                (self.linear_client_id, "LINEAR_REDIRECT_URI", self.linear_redirect_uri),
            )
            for client_id, name, uri in redirects:
                if client_id and (not uri.startswith("https://") or "localhost" in uri):
                    raise ValueError(f"{name} must be a public https:// URL in production.")

            # Login and the connector share one GitHub OAuth app, which has a single callback
            # URL. GitHub accepts any path below it on the same origin, so register the origin.
            if self.github_client_id and _origin(self.github_login_redirect_uri) != _origin(
                self.github_redirect_uri
            ):
                raise ValueError(
                    "GITHUB_LOGIN_REDIRECT_URI and GITHUB_REDIRECT_URI must use the same origin, "
                    "because both use one GitHub OAuth app."
                )

            if self.ai_default_provider == "mock":
                raise ValueError(
                    "AI_DEFAULT_PROVIDER=mock is not allowed in production; use gemini or openai."
                )
            if self.ai_default_provider == "openai" and not self.openai_api_key:
                raise ValueError(
                    "OPENAI_API_KEY must be configured in production when using OpenAI provider."
                )

            if self.ai_default_provider == "gemini" and not self.gemini_api_key:
                raise ValueError(
                    "GEMINI_API_KEY must be configured in production when using Gemini provider."
                )

        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_sync_url(self) -> str:
        """Derive a synchronous database URL for Alembic migrations.

        Alembic runs migrations synchronously and cannot use asyncpg.
        This replaces the async driver with psycopg2.
        """
        return self.database_url.replace("+asyncpg", "+psycopg2")

    @property
    def database_async_url(self) -> str:
        """Return asyncpg-compatible database URL with unsupported sslmode query param stripped."""
        import urllib.parse

        parsed = urllib.parse.urlsplit(self.database_url)
        if not parsed.query:
            return self.database_url
        params = [
            (k, v)
            for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
            if k.lower() != "sslmode"
        ]
        new_query = urllib.parse.urlencode(params)
        return urllib.parse.urlunsplit(
            (parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment)
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_ssl_context(self) -> ssl.SSLContext | None:
        """Build an SSL context when a CA certificate path or PEM content is configured."""
        if not self.database_ca_cert:
            return None

        cert_val = self.database_ca_cert.strip()
        if "-----BEGIN CERTIFICATE-----" in cert_val:
            # Support inline PEM content (e.g. Render environment variable)
            return ssl.create_default_context(cadata=cert_val.replace("\\n", "\n"))

        ca_path = Path(cert_val).expanduser().resolve()
        if not ca_path.exists():
            raise ValueError(f"Configured DATABASE_CA_CERT file not found: {ca_path}")

        return ssl.create_default_context(cafile=str(ca_path))

    @property
    def database_connect_args(self) -> dict[str, ssl.SSLContext | bool]:
        """Build asyncpg connection arguments for the configured TLS mode."""
        if self.database_ssl_mode == "disable":
            return {}

        ssl_context = self.database_ssl_context
        if ssl_context is not None:
            return {"ssl": ssl_context}
        return {"ssl": True}


# Global settings singleton loaded from environment
settings = Settings()  # type: ignore[call-arg]
