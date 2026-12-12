"""Unit tests for application configuration and Aiven database settings."""

import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from kontexa.core.config import Settings


def test_tests_do_not_load_local_dotenv() -> None:
    """A developer's backend/.env must never leak production values into the test run."""
    assert Settings.model_config.get("env_file") is None


def test_default_settings_load_without_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Settings instantiates with default values when no env vars are set."""
    monkeypatch.delenv("APP_ENV")
    s = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
    )
    assert s.app_name == "Kontexa Backend"
    assert s.app_version == "0.1.0"
    assert s.app_env == "development"
    assert s.database_pool_size == 5
    assert s.database_max_overflow == 10
    assert s.health_check_timeout_seconds == 2.0


def test_database_sync_url_replaces_asyncpg_with_psycopg2() -> None:
    """Verify the sync URL derivation swaps the async driver for Alembic compatibility."""
    s = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user:pass@host:5432/db",
    )
    assert s.database_sync_url == "postgresql+psycopg2://user:pass@host:5432/db"


def test_database_sync_url_preserves_query_params() -> None:
    """Verify sync URL derivation keeps query parameters like sslmode intact."""
    s = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user:pass@host:5432/db?sslmode=require",
    )
    assert s.database_sync_url == "postgresql+psycopg2://user:pass@host:5432/db?sslmode=require"


def test_database_ssl_context_is_none_when_no_cert_configured() -> None:
    """Verify no SSL context is created when DATABASE_CA_CERT is not set."""
    s = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        database_ca_cert=None,
    )
    assert s.database_ssl_context is None


def test_database_ssl_context_raises_when_cert_path_does_not_exist() -> None:
    """Verify ValueError is raised when configured DATABASE_CA_CERT file is missing."""
    import pytest

    s = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        database_ca_cert="/nonexistent/path/ca.pem",
    )
    with pytest.raises(ValueError, match="DATABASE_CA_CERT file not found"):
        _ = s.database_ssl_context


def test_database_ssl_context_is_created_when_valid_cert_exists() -> None:
    """Verify a configured certificate path is passed to SSL context construction."""
    with tempfile.NamedTemporaryFile(suffix=".pem", delete=False, mode="w") as file:
        cert_path = file.name

    context = Mock()
    try:
        with patch(
            "kontexa.core.config.ssl.create_default_context", return_value=context
        ) as create:
            settings = Settings(
                _env_file=None,
                database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
                database_ca_cert=cert_path,
                database_ssl_mode="require",
            )
            assert settings.database_connect_args == {"ssl": context}
            create.assert_called_once_with(cafile=cert_path)
    finally:
        Path(cert_path).unlink(missing_ok=True)


def test_database_connect_args_enable_tls_without_a_ca_certificate() -> None:
    """Verify Aiven connections remain encrypted when a CA path is supplied separately."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        database_ssl_mode="require",
    )
    assert settings.database_connect_args == {"ssl": True}


def test_database_connect_args_disable_tls_for_local_development() -> None:
    """Verify local Docker PostgreSQL does not receive unsupported TLS arguments."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        database_ssl_mode="disable",
    )
    assert settings.database_connect_args == {}


def test_database_pool_size_is_configurable() -> None:
    """Verify pool settings can be overridden."""
    s = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        database_pool_size=3,
        database_max_overflow=5,
    )
    assert s.database_pool_size == 3
    assert s.database_max_overflow == 5


def test_cors_origins_default() -> None:
    """Verify CORS origins defaults to localhost:3000."""
    s = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
    )
    assert s.cors_origins == ["http://localhost:3000"]
    assert s.api_v1_prefix == "/api/v1"


def test_production_fails_when_debug_is_enabled() -> None:
    """Verify production environment rejects debug=True."""
    import pytest

    with pytest.raises(ValueError, match="DEBUG must be False in production environment"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=True,
            database_ssl_mode="require",
            database_url="postgresql+asyncpg://user:pass@db.example.com:5432/db",
            cors_origins=["https://app.kontexa.ai"],
        )


def test_production_fails_when_ssl_mode_is_disabled() -> None:
    """Verify production environment rejects disabled database SSL mode."""
    import pytest

    with pytest.raises(
        ValueError, match="DATABASE_SSL_MODE must be 'require' in production environment"
    ):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            database_ssl_mode="disable",
            database_url="postgresql+asyncpg://user:pass@db.example.com:5432/db",
            cors_origins=["https://app.kontexa.ai"],
        )


def test_production_fails_when_cors_contains_wildcard() -> None:
    """Verify production environment rejects wildcard CORS origins."""
    import pytest

    with pytest.raises(ValueError, match=r"CORS wildcard '\*' is strictly prohibited"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            database_ssl_mode="require",
            database_url="postgresql+asyncpg://user:pass@db.example.com:5432/db",
            cors_origins=["*"],
        )


def test_production_fails_when_cors_contains_localhost() -> None:
    """Verify production environment rejects localhost in CORS origins."""
    import pytest

    with pytest.raises(ValueError, match="is not permitted in production"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            database_ssl_mode="require",
            database_url="postgresql+asyncpg://user:pass@db.example.com:5432/db",
            cors_origins=["https://app.kontexa.ai", "http://localhost:3000"],
        )


def test_production_fails_when_database_points_to_localhost() -> None:
    """Verify production environment rejects localhost database hostnames."""
    import pytest

    with pytest.raises(ValueError, match="DATABASE_URL must point to a remote managed database"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            database_ssl_mode="require",
            database_url="postgresql+asyncpg://user:pass@127.0.0.1:5432/db",
            cors_origins=["https://app.kontexa.ai"],
        )


def test_valid_production_settings_pass() -> None:
    """Verify valid production settings instantiate without error."""
    s = Settings(
        _env_file=None,
        app_env="production",
        debug=False,
        database_ssl_mode="require",
        database_url="postgresql+asyncpg://user:pass@db.example.com:5432/db",
        cors_origins=["https://app.kontexa.ai"],
        csrf_secret="prod-secure-csrf-secret-value-123456",
        connector_encryption_key="prod-secure-encryption-key-32bytes!",
        github_webhook_secret="prod-webhook-secret-value-1234567890",
        ai_default_provider="gemini",
        gemini_api_key="test-gemini-key",
    )
    assert s.app_env == "production"
    assert s.debug is False
    assert s.database_ssl_mode == "require"


def test_production_rejects_mock_ai_provider() -> None:
    """Production must never silently answer with the mock provider."""
    with pytest.raises(ValueError, match="AI_DEFAULT_PROVIDER=mock"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            app_env="production",
            debug=False,
            database_ssl_mode="require",
            database_url="postgresql+asyncpg://user:pass@db.example.com:5432/db",
            cors_origins=["https://app.kontexa.ai"],
            csrf_secret="prod-secure-csrf-secret-value-123456",
            connector_encryption_key="prod-secure-encryption-key-32bytes!",
            github_webhook_secret="prod-webhook-secret-value-1234567890",
            ai_default_provider="mock",
        )


def test_production_rejects_dev_default_secrets() -> None:
    """Verify production environment rejects default dev CSRF and encryption keys."""
    import pytest

    with pytest.raises(ValueError, match="CSRF_SECRET"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            database_ssl_mode="require",
            database_url="postgresql+asyncpg://user:pass@remote.db:5432/prod?ssl=require",
            cors_origins=["https://app.kontexa.app"],
            csrf_secret="dev-csrf-secret-change-in-production-kontexa-secure",
            connector_encryption_key="prod-secure-encryption-key-32bytes!",
            github_webhook_secret="prod-webhook-secret-value-1234567890",
        )

    with pytest.raises(ValueError, match="CONNECTOR_ENCRYPTION_KEY"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            database_ssl_mode="require",
            database_url="postgresql+asyncpg://user:pass@remote.db:5432/prod?ssl=require",
            cors_origins=["https://app.kontexa.app"],
            csrf_secret="prod-secure-csrf-secret-value-123456",
            connector_encryption_key="kontexa-dev-connector-encryption-key-32b!",
        )


def test_database_async_url_strips_sslmode_query_param() -> None:
    """Verify asyncpg URL strips sslmode while preserving database_sync_url sslmode."""
    s = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user:pass@aiven.host:5432/defaultdb?sslmode=require",
        database_ssl_mode="require",
    )
    assert s.database_async_url == "postgresql+asyncpg://user:pass@aiven.host:5432/defaultdb"
    assert (
        s.database_sync_url
        == "postgresql+psycopg2://user:pass@aiven.host:5432/defaultdb?sslmode=require"
    )
    assert s.database_connect_args == {"ssl": True}


def _production(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "app_env": "production",
        "database_ssl_mode": "require",
        "database_url": "postgresql+asyncpg://user:pass@db.example.com:5432/db",
        "cors_origins": ["https://app.kontexa.ai"],
        "csrf_secret": "prod-secure-csrf-secret-value-123456",
        "connector_encryption_key": "prod-secure-encryption-key-32bytes!",
        "github_webhook_secret": "prod-webhook-secret-value-1234567890",
        "ai_default_provider": "gemini",
        "gemini_api_key": "test-gemini-key",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_production_rejects_the_public_default_webhook_secret() -> None:
    with pytest.raises(ValueError, match="GITHUB_WEBHOOK_SECRET"):
        _production(github_webhook_secret="dev-github-webhook-secret-kontexa")


def test_production_rejects_short_secrets() -> None:
    with pytest.raises(ValueError, match="CSRF_SECRET must be at least 32"):
        _production(csrf_secret="short-secret")
    with pytest.raises(ValueError, match="CONNECTOR_ENCRYPTION_KEY must be at least 32"):
        _production(connector_encryption_key="short-key")


def test_production_requires_public_https_redirects_for_configured_oauth() -> None:
    # Unconfigured providers keep their localhost defaults without failing.
    assert _production().google_client_id is None
    with pytest.raises(ValueError, match="GOOGLE_REDIRECT_URI"):
        _production(google_client_id="id", google_client_secret="secret")
    ok = _production(
        github_client_id="id",
        github_client_secret="secret",
        github_login_redirect_uri="https://app.kontexa.ai/auth/github/callback",
        github_redirect_uri="https://app.kontexa.ai/connectors/github/callback",
    )
    assert ok.github_client_id == "id"


def test_production_requires_github_redirects_on_one_origin() -> None:
    # One GitHub OAuth app has a single callback URL, so both redirects must share its origin.
    with pytest.raises(ValueError, match="same origin"):
        _production(
            github_client_id="id",
            github_client_secret="secret",
            github_login_redirect_uri="https://app.kontexa.ai/auth/github/callback",
            github_redirect_uri="https://www.kontexa.ai/connectors/github/callback",
        )
