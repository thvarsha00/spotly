import pytest
from pydantic import ValidationError

from app.config import DEV_JWT_SECRET_PLACEHOLDER, Settings


def test_development_can_use_development_only_default():
    """Test that in development mode, default JWT placeholder is allowed."""
    # Omitted ENVIRONMENT (defaults to development)
    default_cfg = Settings(_env_file=None)
    assert default_cfg.ENVIRONMENT == "development"
    assert default_cfg.JWT_SECRET == DEV_JWT_SECRET_PLACEHOLDER

    # Explicit ENVIRONMENT="development"
    explicit_dev_cfg = Settings(_env_file=None, ENVIRONMENT="development")
    assert explicit_dev_cfg.JWT_SECRET == DEV_JWT_SECRET_PLACEHOLDER


def test_production_rejects_development_placeholder():
    """Test that production mode rejects the default development placeholder."""
    # Explicit placeholder in production
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            JWT_SECRET=DEV_JWT_SECRET_PLACEHOLDER,
        )
    assert "JWT_SECRET must be explicitly set" in str(exc_info.value)

    # Empty secret in production
    with pytest.raises(ValidationError) as exc_info_empty:
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            JWT_SECRET="",
        )
    assert "JWT_SECRET must be explicitly set" in str(exc_info_empty.value)

    # Omitted JWT_SECRET in production (defaults to DEV_JWT_SECRET_PLACEHOLDER)
    with pytest.raises(ValidationError) as exc_info_default:
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
        )
    assert "JWT_SECRET must be explicitly set" in str(exc_info_default.value)


def test_production_rejects_secrets_shorter_than_32_utf8_bytes():
    """Test that production mode rejects secrets shorter than 32 UTF-8 bytes."""
    # 31 ASCII characters = 31 bytes
    short_ascii_secret = "a" * 31
    with pytest.raises(ValidationError) as exc_info_ascii:
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            JWT_SECRET=short_ascii_secret,
        )
    assert "at least 32 UTF-8 bytes" in str(exc_info_ascii.value)

    # Multibyte: 10 Euro symbols = 30 UTF-8 bytes (< 32 bytes)
    short_multibyte_secret = "€" * 10
    assert len(short_multibyte_secret.encode("utf-8")) == 30
    with pytest.raises(ValidationError) as exc_info_mb:
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            JWT_SECRET=short_multibyte_secret,
        )
    assert "at least 32 UTF-8 bytes" in str(exc_info_mb.value)


def test_production_accepts_sufficiently_long_secret():
    """Test that production mode accepts secrets of 32 or more UTF-8 bytes."""
    # Exactly 32 bytes ASCII
    valid_32_bytes = "a" * 32
    cfg_32 = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        JWT_SECRET=valid_32_bytes,
    )
    assert cfg_32.JWT_SECRET == valid_32_bytes

    # Long secret (64 bytes)
    valid_64_bytes = "a" * 64
    cfg_64 = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        JWT_SECRET=valid_64_bytes,
    )
    assert cfg_64.JWT_SECRET == valid_64_bytes

    # Multibyte: 11 Euro symbols = 33 UTF-8 bytes (>= 32 bytes)
    valid_multibyte = "€" * 11
    assert len(valid_multibyte.encode("utf-8")) == 33
    cfg_mb = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        JWT_SECRET=valid_multibyte,
    )
    assert cfg_mb.JWT_SECRET == valid_multibyte


def test_production_configuration_errors_do_not_expose_secret():
    """Test that validation errors never print or leak the secret value."""
    canary_short_secret = "super-secret-canary-key-short"
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            JWT_SECRET=canary_short_secret,
        )

    error_message = str(exc_info.value)
    error_repr = repr(exc_info.value)

    # Ensure canary is nowhere in string or repr
    assert canary_short_secret not in error_message
    assert canary_short_secret not in error_repr

    # Inspect the structured error list
    for err in exc_info.value.errors():
        assert canary_short_secret not in str(err)
        assert err["input"] == "[REDACTED]"


def test_jwt_algorithm_is_configurable_with_hs256_default():
    """Test that JWT_ALGORITHM defaults to HS256 and remains configurable."""
    default_cfg = Settings(_env_file=None)
    assert default_cfg.JWT_ALGORITHM == "HS256"

    custom_cfg = Settings(_env_file=None, JWT_ALGORITHM="HS384")
    assert custom_cfg.JWT_ALGORITHM == "HS384"


def test_env_file_resolution_paths_configured():
    """Test that Settings specifies the project root .env as the single canonical configuration source."""
    from app.config import PROJECT_ROOT

    # Verify project root resolution contains backend directory and .env.example
    assert (PROJECT_ROOT / "backend").is_dir()
    assert (PROJECT_ROOT / ".env.example").is_file()

    # Verify that model_config env_file is exactly the canonical root .env file
    env_file = Settings.model_config.get("env_file")
    assert env_file == PROJECT_ROOT / ".env"
